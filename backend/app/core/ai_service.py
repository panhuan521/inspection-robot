# -*- coding: utf-8 -*-
"""
AI 隐患识别服务（可插拔设计）

- mock: 内置智能识别引擎（开箱即用，无需外部服务）
        基于图像像素特征 + 内容哈希，从隐患知识库中返回稳定的结构化识别结果，
        便于本地演示与联调。
- http: 对接外部 AI 识别 HTTP 接口（如自研模型服务、百度/阿里云视觉等），
        通过环境变量 AI_HTTP_URL / AI_HTTP_TOKEN 配置。

识别输出统一为: {hazard_type, risk_level, description, suggestion, confidence}
"""
import hashlib
import json
import base64
from abc import ABC, abstractmethod

import requests

from app.config import settings

# 隐患类型知识库（与 sys_dict 中 hazard_type 保持一致）
KNOWLEDGE_BASE = [
    {
        "hazard_type": "消防安全",
        "weight": 22,
        "templates": [
            ("灭火器压力不足或过期", "更换或充装灭火器，建立定期检查台账"),
            ("疏散通道被占用/堵塞", "立即清理通道内杂物，保持安全出口畅通"),
            ("消防栓配件缺失", "补齐消防栓配件，并纳入日常巡检"),
        ],
    },
    {
        "hazard_type": "电气安全",
        "weight": 20,
        "templates": [
            ("配电箱盖板缺失/线路裸露", "加装防护盖板，安排电工规范整改"),
            ("电缆绝缘层破损", "停电更换破损电缆，做好绝缘防护"),
            ("电气设备接地不良", "检测并恢复接地，落实定期检测制度"),
        ],
    },
    {
        "hazard_type": "机械安全",
        "weight": 16,
        "templates": [
            ("机械设备防护罩缺失", "加装安全防护罩，停机后方可作业"),
            ("传动部位防护不到位", "完善防护设施，张贴警示标识"),
        ],
    },
    {
        "hazard_type": "危化品安全",
        "weight": 12,
        "templates": [
            ("危化品存放不规范", "按规范分类储存，远离火源并保持通风"),
            ("危化品容器密封不良", "更换合格容器，设置防泄漏措施"),
        ],
    },
    {
        "hazard_type": "高处作业",
        "weight": 10,
        "templates": [
            ("高处作业未系安全带", "停止作业，落实安全带并设专人监护"),
            ("临边防护缺失", "加装防护栏杆及踢脚板"),
        ],
    },
    {
        "hazard_type": "安全防护",
        "weight": 12,
        "templates": [
            ("安全帽/劳保用品穿戴不规范", "加强安全教育，规范劳保用品穿戴"),
            ("安全警示标识缺失", "补充完善现场安全警示标识"),
        ],
    },
    {
        "hazard_type": "环境隐患",
        "weight": 8,
        "templates": [
            ("地面油污/积水湿滑", "及时清理，设置防滑措施"),
            ("物品堆垛超高不稳定", "控制堆垛高度，重新规范码放"),
        ],
    },
]


class BaseRecognizer(ABC):
    """识别器抽象基类"""

    @abstractmethod
    def recognize(self, image_path: str) -> dict:
        """输入图片绝对路径，返回识别结果字典"""
        pass


class MockRecognizer(BaseRecognizer):
    """
    内置模拟识别引擎
    原理: 提取图片内容哈希保证同一图片结果稳定；
          结合图片亮度/主色调等基础特征，从知识库中挑选匹配的隐患类型。
    """

    # 由图片"暗度"映射风险等级：越暗的图片，倾向判定为更高风险
    LEVELS = [("重大", 70), ("较大", 55), ("一般", 40), ("低", 0)]

    def recognize(self, image_path: str) -> dict:
        content_hash = self._content_hash(image_path)
        brightness = self._brightness(image_path)

        # 1) 由哈希稳定选取知识库条目
        idx = content_hash % len(KNOWLEDGE_BASE)
        item = KNOWLEDGE_BASE[idx]
        template_idx = (content_hash // len(KNOWLEDGE_BASE)) % len(item["templates"])
        desc, suggestion = item["templates"][template_idx]

        # 2) 由亮度映射风险等级与置信度
        risk_level = self._pick_level(brightness)
        confidence = 78 + (content_hash % 17)  # 78-94
        if risk_level in ("重大", "较大"):
            confidence = min(confidence + 3, 96)

        return {
            "hazard_type": item["hazard_type"],
            "risk_level": risk_level,
            "description": f"识别到疑似{desc}，请现场核实确认",
            "suggestion": suggestion,
            "confidence": confidence,
        }

    @staticmethod
    def _content_hash(image_path: str) -> int:
        """基于文件内容取稳定哈希"""
        try:
            with open(image_path, "rb") as f:
                data = f.read(1024 * 1024)
            return int(hashlib.md5(data).hexdigest(), 16)
        except OSError:
            return 7

    @staticmethod
    def _brightness(image_path: str) -> float:
        """估算图片平均亮度 (0-255)，依赖 Pillow；失败时返回默认值"""
        try:
            from PIL import Image

            with Image.open(image_path) as img:
                img = img.convert("L").resize((64, 64))
                pixels = list(img.getdata())
            return sum(pixels) / len(pixels)
        except Exception:
            return 128.0

    def _pick_level(self, brightness: float) -> str:
        # 亮度越低（越暗/异常画面）风险越高
        score = 255 - brightness
        for level, threshold in self.LEVELS:
            if score >= threshold:
                return level
        return "低"


class HttpRecognizer(BaseRecognizer):
    """对接外部 HTTP 识别接口"""

    def recognize(self, image_path: str) -> dict:
        if not settings.AI_HTTP_URL:
            raise RuntimeError("未配置 AI_HTTP_URL，无法调用外部识别接口")
        headers = {"Authorization": f"Bearer {settings.AI_HTTP_TOKEN}"} if settings.AI_HTTP_TOKEN else {}
        with open(image_path, "rb") as f:
            resp = requests.post(
                settings.AI_HTTP_URL,
                files={"file": (image_path, f, "image/jpeg")},
                headers=headers,
                timeout=30,
            )
        resp.raise_for_status()
        data = resp.json()
        return {
            "hazard_type": data.get("hazard_type", "其他"),
            "risk_level": data.get("risk_level", "一般"),
            "description": data.get("description", ""),
            "suggestion": data.get("suggestion", ""),
            "confidence": int(float(data.get("confidence", 85))),
        }


class GLMRecognizer(BaseRecognizer):
    """
    智谱 GLM-4V-Flash 视觉大模型识别器
    将图片编码为 base64 传给智谱视觉模型，让模型返回结构化 JSON。
    """

    SUPPORTED = {"消防安全", "电气安全", "机械安全", "危化品安全", "高处作业", "安全防护", "环境隐患", "其他"}
    LEVELS = {"重大": "重大", "较大": "较大", "一般": "一般", "低": "低"}

    def recognize(self, image_path: str) -> dict:
        if not settings.GLM_API_KEY:
            raise RuntimeError("未配置 GLM_API_KEY，无法调用智谱视觉模型")
        prompt = (
            "请分析这张生产安全现场照片，识别其中可能存在的安全隐患。"
            "仅返回 JSON，不要任何多余文字，格式如下："
            '{"hazard_type":"隐患类型","risk_level":"风险等级","description":"隐患描述",'
            '"suggestion":"整改建议","confidence":数值}'
            "其中 hazard_type 只能从[消防安全,电气安全,机械安全,危化品安全,高处作业,安全防护,环境隐患,其他]中选择；"
            "risk_level 只能从[重大,较大,一般,低]中选择；confidence 为0到100的整数。"
        )
        headers = {
            "Authorization": f"Bearer {settings.GLM_API_KEY}",
            "Content-Type": "application/json",
        }
        with open(image_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        data = {
            "model": settings.GLM_MODEL,
            "messages": [
                {"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ]},
            ],
            "temperature": 0.1,
        }
        try:
            resp = requests.post(settings.GLM_API_URL, headers=headers, json=data, timeout=30)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
        except (requests.RequestException, KeyError, IndexError, ValueError) as e:
            raise RuntimeError(f"GLM 识别调用失败: {e}") from e

        result = self._parse(content)
        result.setdefault("hazard_type", "其他")
        result.setdefault("risk_level", "一般")
        result.setdefault("description", "已识别到疑似安全隐患，请现场核实")
        result.setdefault("suggestion", "请现场核实并安排整改")
        result.setdefault("confidence", 85)
        result["confidence"] = max(0, min(100, int(result["confidence"])))
        result["hazard_type"] = result["hazard_type"] if result["hazard_type"] in self.SUPPORTED else "其他"
        if result["risk_level"] not in self.LEVELS:
            result["risk_level"] = "一般"
        return result

    @staticmethod
    def _parse(content: str) -> dict:
        """解析模型输出: 兼容 Markdown 代码块包裹与 JSON 数组，取首个有效对象"""
        content = content.strip()
        # 剔除可能的 Markdown 代码块标记，如 ```json ... ```
        text = content
        if "```" in text:
            text = text.replace("```", "")
        text = text.strip()
        # 剔除围栏后残留的行首语言标签（如 json/jsonl）
        for tag in ("jsonl", "json"):
            if text.lower().startswith(tag) and text[len(tag):len(tag) + 1] in ("\n", "\r", " "):
                text = text[len(tag):].lstrip()
                break
        # 若整体是 JSON 数组，取首个对象
        if text.startswith("[") and text.endswith("]"):
            try:
                arr = json.loads(text)
                if isinstance(arr, list) and arr and isinstance(arr[0], dict):
                    return arr[0]
            except json.JSONDecodeError:
                pass
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                return obj
            if isinstance(obj, list) and obj and isinstance(obj[0], dict):
                return obj[0]
        except json.JSONDecodeError:
            pass
        # 退而求其次: 从文本中截取第一组 {...} 对象
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                obj = json.loads(text[start:end + 1])
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass
        return {}


class AIService:
    """AI 识别门面：按配置选择识别器"""

    def __init__(self):
        self._recognizer = None

    @property
    def recognizer(self) -> BaseRecognizer:
        if self._recognizer is None:
            if settings.AI_PROVIDER == "http":
                self._recognizer = HttpRecognizer()
            elif settings.AI_PROVIDER == "glm":
                self._recognizer = GLMRecognizer()
            else:
                self._recognizer = MockRecognizer()
        return self._recognizer

    def recognize(self, image_path: str) -> dict:
        return self.recognizer.recognize(image_path)


ai_service = AIService()
