"""把 CLI 作为可选的首选层。每题独立，失败一次后只走指定备用。"""
import cli_bridge as cli
from providers import IMAGE_MODELS, local_options, model_options


def control(action, data, provider=None):
    allowed = {'provider'} if action in ('models', 'status') else {'provider', 'allow_cloud', 'model', 'thinking', 'effort'}
    if set(data) - allowed:
        raise ValueError('CLI 检查接口不接受自定义指令、题目、凭证或路径。')
    name = cli.code(provider or data.get('provider'))
    if action == 'status':
        return cli.status(name)
    if action == 'models':
        return cli.models(name)
    if action != 'test' or data.get('allow_cloud') is not True:
        raise ValueError('请明确允许 CLI 连通性测试。')
    settings = cli.options(name, data.get('model', ''), data.get('thinking', data.get('effort', '')))
    return cli.test_connection(settings)


class Route:
    def __init__(self, request):
        self.has_image = bool(request.get('images') or request.get('has_image'))
        if request.get('allow_cloud') is not True or (self.has_image and request.get('allow_cloud_image') is not True):
            raise ValueError('未允许将本题交给在线 CLI。')
        if request.get('api_key') or request.get('use_temporary') or request.get('endpoint'):
            raise ValueError('CLI 使用独立登录，不能传入密钥或自定义地址。')
        self.opt = cli.options(request['provider'], request.get('model', ''),
                               request.get('thinking', request.get('effort', '')))
        self.name = self.opt['provider']
        self.local = local_options(request['fallback']) if request.get('fallback') is not None else None
        if self.local and self.has_image and self.local['provider'] not in ('portable', 'ollama'):
            raise ValueError('带图题的本机备用必须支持读图。')
        self.backup = self.local
        api = request.get('api_fallback')
        if api is not None:
            if (not isinstance(api, dict) or api.get('provider') not in IMAGE_MODELS
                    or set(api) - {'provider', 'model', 'thinking', 'endpoint', 'use_temporary'}
                    or not isinstance(api.get('use_temporary', False), bool)):
                raise ValueError('请使用设置页选定的一个在线 API 作为备用。')
            options = model_options(api['provider'], api.get('model'), api.get('thinking'), api.get('endpoint', ''))
            self.backup = dict(options, use_temporary=api.get('use_temporary', False), fallback=self.local,
                               allow_cloud=True, allow_cloud_image=self.has_image)
        self.reason = ''

    def generate(self, handler, messages, session, images, transcribing=False, extracted=False):
        """转录失败后不重复尝试相同 CLI。仅在实际切到 API 时取用临时密钥。"""
        if not self.reason:
            try:
                if images and self.name == 'antigravity':
                    if not extracted:
                        raise cli.Unavailable('agy 需要先提取题图信息，请配置本机视觉模型或支持读图的在线备用。')
                    reply = cli.generate(self.opt, messages)
                    reply['image_mode'] = 'transcript'
                else:
                    reply = cli.generate(self.opt, messages, images[0] if images else None)
                    if images:
                        reply['image_mode'] = 'original'
                return reply
            except cli.Unavailable as exc:
                self.reason = str(exc)
        if not self.backup:
            raise cli.Unavailable(self.reason)
        if transcribing and self.backup.get('use_temporary'):
            key, expired = handler.credentials(self.backup, True)
            if expired:
                raise cli.Unavailable('备用 API 的临时密钥已失效。')
            self.backup.update(api_key=key, use_temporary=False)
        result = handler.generate_answer(self.backup, messages, session=session,
                                         has_image=self.has_image, images=images)
        if transcribing and result.get('fallback_from') and self.local:
            self.backup = self.local
        via = [self.name]
        if result.get('fallback_from'):
            via.append(result['fallback_from'])
        result.update(fallback_from=self.name, fallback_chain=via, fallback_reason=self.reason)
        return result
