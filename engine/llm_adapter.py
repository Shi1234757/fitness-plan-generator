"""
健身计划生成器 — LLM 适配器
OpenAI 兼容 API 调用封装，支持 DeepSeek / 通义千问 / Kimi / Ollama 等
"""

import json
import re
import urllib.request
import urllib.error
import ssl
from typing import Optional, Tuple


class LLMAdapter:
    """LLM 调用适配器，封装 OpenAI 兼容 HTTP API"""

    # 默认模型
    DEFAULT_MODEL = "deepseek-chat"
    DEFAULT_BASE_URL = "https://api.deepseek.com"

    # 超时（秒）
    TIMEOUT = 30

    def __init__(self, db=None):
        """
        db: Database 实例，用于读取/写入 LLM 配置。
            若为 None 则使用内置默认值（仅测试用）。
        """
        self._db = db

    # ============================================================
    # 配置读取
    # ============================================================

    def _get_config(self, key: str, default: str = "") -> str:
        """从数据库读取 LLM 配置，若无则返回 default"""
        if self._db is None:
            return default
        try:
            # 注意：get_setting 是 server.db_adapter 的模块级函数，
            # 不是 DBAdapter 实例方法，这里必须显式导入调用。
            from server.db_adapter import get_setting
            return get_setting(self._db, key) or default
        except Exception:
            return default

    @property
    def base_url(self) -> str:
        url = self._get_config("llm_base_url", "").strip()
        return url.rstrip("/") if url else self.DEFAULT_BASE_URL

    @property
    def api_key(self) -> str:
        return self._get_config("llm_api_key", "").strip()

    @property
    def model(self) -> str:
        m = self._get_config("llm_model", "").strip()
        return m if m else self.DEFAULT_MODEL

    @property
    def enabled(self) -> bool:
        """LLM 功能是否已启用（配置了 API Key 且开关打开）"""
        if not self.api_key:
            return False
        enabled_str = self._get_config("llm_enabled", "false").strip().lower()
        return enabled_str == "true"

    # ============================================================
    # 核心调用方法
    # ============================================================

    def call(self, system_prompt: str, user_prompt: str,
             temperature: float = 0.7) -> Tuple[bool, str]:
        """
        调用 LLM，返回 (success, content)。

        system_prompt: 系统提示词（角色设定）
        user_prompt:   用户提示词（具体任务）
        temperature:   生成温度

        返回 (True, 响应文本) 或 (False, 错误信息)
        """
        if not self.enabled:
            return False, "LLM 功能未启用，请先在设置中配置 API Key"

        endpoint = f"{self.base_url}/v1/chat/completions"

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": 4096,
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        try:
            req = urllib.request.Request(
                endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )

            # 忽略 SSL 证书验证（兼容自签名 / 内网环境）
            ctx = ssl.create_default_context()
            resp = urllib.request.urlopen(req, timeout=self.TIMEOUT, context=ctx)
            body = json.loads(resp.read().decode("utf-8"))

            if "choices" in body and len(body["choices"]) > 0:
                content = body["choices"][0]["message"]["content"]
                return True, content
            else:
                return False, f"LLM 返回格式异常: {json.dumps(body, ensure_ascii=False)[:200]}"

        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8")[:300]
            except Exception:
                pass
            return False, f"API 请求失败 (HTTP {e.code}): {err_body}"
        except urllib.error.URLError as e:
            return False, f"网络连接失败: {str(e.reason)}"
        except Exception as e:
            return False, f"LLM 调用异常: {str(e)}"

    def check_connection(self) -> Tuple[bool, str]:
        """测试 LLM 连接是否可用"""
        ok, content = self.call(
            system_prompt="你是一个助手，只回复 OK。",
            user_prompt="请回复 OK",
            temperature=0.0,
        )
        if ok and "ok" in content.lower():
            return True, "连接成功"
        elif ok:
            return True, "连接正常（响应非预期但 API 可达）"
        else:
            return False, content

    # ============================================================
    # JSON 提取工具
    # ============================================================

    @staticmethod
    def extract_json(text: str) -> Optional[dict]:
        """
        从 LLM 返回文本中提取 JSON 对象。
        支持纯 JSON、markdown 代码块包裹、前后有说明文字三种格式。
        """
        # 尝试直接解析
        try:
            return json.loads(text.strip())
        except json.JSONDecodeError:
            pass

        # 尝试提取 ```json ... ``` 代码块
        match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass

        # 尝试提取第一个 { 到最后一个 } 之间的内容
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                pass

        return None
