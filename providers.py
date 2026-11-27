import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class ProviderError(RuntimeError):
    pass


KEYS = {'GPT': 'OPENAI_API_KEY', 'DeepSeek': 'DEEPSEEK_API_KEY', '千问': 'DASHSCOPE_API_KEY'}


def read_settings(project: Path) -> dict[str, str]:
    settings = {}
    env_path = project / '.env'
    if env_path.is_file():
        for number, line in enumerate(env_path.read_text(encoding='utf-8-sig').splitlines(), 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            name, separator, value = line.partition('=')
            if not separator or not name.strip().isidentifier():
                raise ValueError(f'.env 第 {number} 行应写成 NAME=value')
            value = value.strip()
            if len(value) >= 2 and value[0] in {'"', "'"} and value[-1] == value[0]:
                value = value[1:-1]
            settings[name.strip()] = value
    return {**settings, **os.environ}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    model: str
    key: str = field(repr=False)

    def ask(self, instructions: str, data: dict, *, json_output: bool = False) -> str:
        prompt = json.dumps(data, ensure_ascii=False)
        if self.name == 'GPT':
            body = {
                'model': self.model, 'instructions': instructions, 'input': prompt,
                'store': False, 'max_output_tokens': 6000,
            }
            if json_output:
                body['text'] = {'format': {'type': 'json_object'}}
        else:
            body = {
                'model': self.model, 'max_tokens': 6000,
                'messages': [{'role': 'system', 'content': instructions},
                             {'role': 'user', 'content': prompt}],
            }
            if self.name == 'DeepSeek':
                body['thinking'] = {'type': 'enabled'}
        result = self.post(body)
        try:
            if self.name == 'GPT':
                if result['status'] != 'completed':
                    raise ProviderError('GPT 返回未完成的结果，可缩短任务或资料后重试。')
                output = '\n'.join(
                    part['text'] for item in result['output'] if item['type'] == 'message'
                    for part in item['content'] if part['type'] == 'output_text'
                )
            else:
                choice = result['choices'][0]
                if choice['finish_reason'] != 'stop':
                    raise ProviderError(f'{self.name} 返回未完成的结果，可缩短任务或资料后重试。')
                output = choice['message']['content']
            if isinstance(output, str) and output.strip():
                return output.strip()
        except (KeyError, IndexError, TypeError):
            pass
        raise ProviderError(f'{self.name} 未返回可用的文本。')

    def post(self, body: dict) -> dict:
        request = Request(self.url, method='POST', data=json.dumps(body).encode('utf-8'), headers={
            'Authorization': f'Bearer {self.key}', 'Content-Type': 'application/json',
        })
        try:
            with build_opener(NoRedirect()).open(request, timeout=180) as response:
                return json.load(response)
        except HTTPError as error:
            hints = {400: '检查请求和模型参数', 401: '检查 API Key 和服务地域',
                     403: '检查模型权限或 API 账户状态', 404: '检查模型名和接口地址',
                     429: '检查额度或限流'}
            hint = hints.get(error.code, '请检查服务状态后重试')
            raise ProviderError(f'{self.name} API HTTP {error.code}，{hint}。') from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise ProviderError(f'{self.name} API 连接失败或响应无效，请检查网络后重试。') from None


def make_providers(settings: dict[str, str]) -> dict[str, Provider]:
    missing = [key for key in KEYS.values() if not settings.get(key)]
    if missing:
        raise ValueError(f'请在项目 .env 中配置 {"、".join(missing)}。')
    qwen = urlsplit(settings.get('QWEN_BASE_URL', 'https://dashscope.aliyuncs.com/compatible-mode/v1'))
    host = qwen.hostname or ''
    supported = (host in {'dashscope.aliyuncs.com', 'dashscope-intl.aliyuncs.com'}
                 or host.endswith(('.dashscope.aliyuncs.com', '.maas.aliyuncs.com')))
    if (qwen.scheme != 'https' or not supported or qwen.netloc != host or qwen.query or qwen.fragment
            or qwen.path.rstrip('/') not in {'/compatible-mode/v1', '/v1'}):
        raise ValueError('QWEN_BASE_URL 应填写阿里云百炼提供的 HTTPS OpenAI 兼容地址。')
    endpoints = {
        'GPT': ('https://api.openai.com/v1/responses', 'OPENAI_MODEL', 'gpt-5-mini'),
        'DeepSeek': ('https://api.deepseek.com/chat/completions', 'DEEPSEEK_MODEL', 'deepseek-flash'),
        '千问': (qwen.geturl().rstrip('/') + '/chat/completions', 'QWEN_MODEL', 'qwen-plus'),
    }
    return {
        name: Provider(name, url, settings.get(model_key) or default, settings[KEYS[name]])
        for name, (url, model_key, default) in endpoints.items()
    }
