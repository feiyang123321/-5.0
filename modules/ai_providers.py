"""
AI 统一调用入口 - 班级学情分析系统 v5.0
支持三层策略：template（本地模板）、api_key（API密钥）、local_llm（本地大模型）
任何模式失败时自动回退到 template 模式
"""

import time
from typing import Optional, Tuple

from utils.logger import get_logger
logger = get_logger()


def _get_config():
    import config
    return config


# ==================== 本地模板规则引擎 ====================

def _template_fallback(prompt: str, system_prompt: str = "") -> str:
    """
    本地模板规则引擎，当 API/本地模型不可用时自动回退到此模式。
    根据 prompt 中的关键词匹配预定义的回复模板。
    """
    prompt_lower = (prompt + system_prompt).lower()

    # 班级整体分析
    if any(kw in prompt_lower for kw in ["班级整体", "班级概况", "班级综合", "全班", "班级所有"]):
        return _tpl_class_overview(prompt)

    # 单科分析
    if any(kw in prompt_lower for kw in ["单科", "科目分析", "学科分析", "这门课", "该科目", "本节课"]):
        return _tpl_subject_analysis(prompt)

    # 学生个体分析
    if any(kw in prompt_lower for kw in ["学生", "该生", "同学", "他", "她", "该同学", "该学生"]):
        return _tpl_student_analysis(prompt)

    # 预警 / 风险
    if any(kw in prompt_lower for kw in ["预警", "风险", "不及格", "挂科", "退步", "下降", "偏科"]):
        return _tpl_warning(prompt)

    # 报告生成
    if any(kw in prompt_lower for kw in ["报告", "学情分析报告", "综合分析报告", "word", "导出"]):
        return _tpl_report(prompt)

    # 通用 fallback
    return (
        "【本地模板模式】\n"
        "当前 AI 服务暂时不可用，以下内容由本地规则引擎生成，仅供参考。\n\n"
        "请根据实际数据结合教学经验进行解读。如需更准确的 AI 分析，\n"
        "请在「AI 设置」中配置 API Key 或连接本地大模型。"
    )


def _tpl_class_overview(prompt: str) -> str:
    return (
        "【班级整体分析（本地模板）】\n\n"
        "1. 整体概况：请结合班级平均分、及格率、优秀率等指标进行综合评价。\n"
        "2. 优势学科：对比各科目平均分，找出班级相对较强的学科。\n"
        "3. 薄弱环节：关注及格率低、平均分偏低的科目，分析共性问题。\n"
        "4. 建议措施：\n"
        "   - 加强薄弱学科的课堂练习与课后辅导\n"
        "   - 对学困生进行一对一帮扶\n"
        "   - 定期组织小测验，及时掌握学习情况\n"
    )


def _tpl_subject_analysis(prompt: str) -> str:
    return (
        "【单科分析（本地模板）】\n\n"
        "1. 成绩分布：分析该科目高分段、中等段、低分段学生占比。\n"
        "2. 主要问题：结合错题分布，找出学生普遍存在的知识盲区。\n"
        "3. 教学建议：\n"
        "   - 针对薄弱知识点增加专项训练\n"
        "   - 调整教学节奏，确保大部分学生能跟上\n"
        "   - 利用错题本，帮助学生归纳总结\n"
    )


def _tpl_student_analysis(prompt: str) -> str:
    return (
        "【学生个体分析（本地模板）】\n\n"
        "1. 成绩趋势：对比历次考试数据，判断该生成绩走势（上升/平稳/下降）。\n"
        "2. 强弱科目：找出该生优势学科和待提升学科。\n"
        "3. 学习建议：\n"
        "   - 巩固优势学科，保持信心\n"
        "   - 针对薄弱科目制定专项提升计划\n"
        "   - 培养良好的学习习惯和时间管理能力\n"
    )


def _tpl_warning(prompt: str) -> str:
    return (
        "【学业预警分析（本地模板）】\n\n"
        "以下学生需要重点关注：\n"
        "- 总分或单科成绩低于及格线的学生\n"
        "- 成绩较上次考试明显退步的学生\n"
        "- 多次作业未交或课堂表现异常的学生\n\n"
        "建议措施：\n"
        "1. 及时与学生谈话，了解学习困难的原因\n"
        "2. 与家长沟通，形成家校合力\n"
        "3. 制定个性化辅导计划，定期跟踪效果\n"
    )


def _tpl_report(prompt: str) -> str:
    return (
        "【学情分析报告（本地模板）】\n\n"
        "一、班级基本情况\n"
        "   [请根据实际班级数据填写班级人数、考试科目等信息]\n\n"
        "二、成绩统计分析\n"
        "   [请结合数据填写平均分、最高分、最低分、及格率、优秀率等]\n\n"
        "三、存在问题分析\n"
        "   [结合实际指出班级整体和个体存在的问题]\n\n"
        "四、教学改进建议\n"
        "   [提出针对性的教学策略和辅导措施]\n\n"
        "五、后续跟踪计划\n"
        "   [制定下次考试前的跟踪和辅导计划]\n"
    )


# ==================== API Key 模式 ====================

def _call_api(prompt: str, system_prompt: str = "", temperature: float = 0.7,
              timeout: int = 30) -> Tuple[Optional[str], Optional[str]]:
    """
    通过 DeepSeek/OpenAI 兼容 API 调用 AI。
    返回 (response_text, error_message)
    """
    config = _get_config()

    api_key = getattr(config, 'DEEPSEEK_API_KEY', None)
    if not api_key:
        return None, "未配置 DEEPSEEK_API_KEY"

    try:
        import openai

        client_kwargs = {}
        base_url = getattr(config, 'DEEPSEEK_BASE_URL', None)
        if base_url:
            client_kwargs['base_url'] = base_url
        client_kwargs['api_key'] = api_key

        client = openai.OpenAI(**client_kwargs)

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        model = getattr(config, 'DEEPSEEK_MODEL', 'deepseek-chat')

        logger.info(f"调用 AI API: model={model}, prompt长度={len(prompt)}")
        start = time.time()

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            timeout=timeout,
        )

        elapsed = time.time() - start
        logger.info(f"AI API 响应耗时: {elapsed:.1f}s")

        content = response.choices[0].message.content
        if content:
            return content, None
        return None, "API 返回内容为空"

    except ImportError:
        logger.error("openai 库未安装")
        return None, "openai 库未安装，请运行: pip install openai"
    except Exception as e:
        logger.error(f"AI API 调用失败: {e}")
        return None, f"API 调用失败: {str(e)}"


# ==================== 本地大模型模式 ====================

def call_local_llm(prompt: str, system_prompt: str = "",
                   temperature: float = 0.7,
                   timeout: int = 30) -> Tuple[Optional[str], Optional[str]]:
    """
    本地大模型调用接口（预留，不连接本地模型）。
    当配置了本地 Ollama/vLLM 等 OpenAI 兼容后端时，通过此接口调用。
    返回 (response_text, error_message)
    """
    config = _get_config()

    local_url = getattr(config, 'AI_LOCAL_LLM_BASE_URL', None)
    local_model = getattr(config, 'AI_LOCAL_LLM_MODEL', None)

    if not local_url or not local_model:
        return None, "本地大模型未配置，请在「AI设置」中填写本地模型地址和模型名称"

    try:
        import openai

        client = openai.OpenAI(
            base_url=local_url,
            api_key="not-needed"
        )

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        logger.info(f"调用本地大模型: url={local_url}, model={local_model}, prompt长度={len(prompt)}")
        start = time.time()

        response = client.chat.completions.create(
            model=local_model,
            messages=messages,
            temperature=temperature,
            timeout=timeout,
        )

        elapsed = time.time() - start
        logger.info(f"本地大模型响应耗时: {elapsed:.1f}s")

        content = response.choices[0].message.content
        if content:
            return content, None
        return None, "本地模型返回内容为空"

    except ImportError:
        logger.error("openai 库未安装，无法调用本地模型")
        return None, "openai 库未安装，请运行: pip install openai"
    except Exception as e:
        logger.error(f"本地大模型调用失败: {e}")
        return None, f"本地模型调用失败: {str(e)}"


# ==================== 统一智能路由入口 ====================

def call_ai_intelligent(prompt: str, system_prompt: str = "",
                        temperature: float = 0.7,
                        timeout: int = 30) -> str:
    """
    AI 统一智能调用入口。

    路由策略：
      1. 检查 AI_TEMPLATE_FALLBACK 配置，若为真则直接使用模板模式
      2. 优先尝试 api_key 模式（若已配置 API Key）
      3. 尝试 local_llm 模式（若已配置本地大模型）
      4. 任何模式失败时自动回退到 template 模式

    参数：
        prompt: 用户提示词
        system_prompt: 系统提示词（可选）
        temperature: 温度参数（仅 API/本地 模式有效）
        timeout: API 调用超时时间（秒）

    返回：
        AI 生成的文本内容（字符串）
    """
    config = _get_config()

    # 强制使用模板模式
    if getattr(config, "AI_TEMPLATE_FALLBACK", False):
        logger.info("AI_TEMPLATE_FALLBACK=True，使用本地模板模式")
        return _template_fallback(prompt, system_prompt)

    provider = getattr(config, "AI_PROVIDER", "deepseek")
    errors = []

    # 尝试本地大模型模式（优先）
    if getattr(config, "AI_LOCAL_LLM_ENABLED", False):
        logger.info(f"尝试 AI 模式: local_llm")
        result, error = call_local_llm(
            prompt, system_prompt,
            temperature=temperature,
            timeout=timeout
        )
        if result:
            return result
        errors.append(f"local_llm: {error}")
        logger.warning(f"本地大模型模式失败: {error}")

    # 尝试 API Key 模式（回退）
    api_key = getattr(config, "DEEPSEEK_API_KEY", None)
    if api_key:
        logger.info(f"尝试 AI 模式: api_key ({provider})")
        result, error = _call_api(
            prompt, system_prompt, temperature,
            timeout=timeout
        )
        if result:
            return result
        errors.append(f"api_key: {error}")
        logger.warning(f"API Key 模式失败: {error}")

    # 回退到本地模板（附带失败原因）
    logger.info(f"所有 AI 模式失败，回退到 template 模式。错误记录: {errors}")
    fallback = _template_fallback(prompt, system_prompt)
    if errors:
        error_summary = "；".join(errors[:2])
        fallback = (
            f"⚠️ **AI 调用失败，已回退本地模板**\n\n"
            f"失败原因：{error_summary}\n\n"
            f"---\n\n"
            f"{fallback}"
        )
    return fallback


def call_ai(prompt: str, system_prompt: str = "",
            temperature: float = 0.7) -> str:
    """
    call_ai_intelligent 的简写别名，保持向后兼容。
    """
    return call_ai_intelligent(prompt, system_prompt, temperature)


# ==================== 状态查询工具函数 ====================

def get_ai_status() -> dict:
    """
    查询当前 AI 各模式的可用状态。
    返回包含各模式状态信息的字典。
    """
    config = _get_config()
    status = {
        "template_available": True,
        "api_key_configured": False,
        "api_key_working": None,
        "local_llm_enabled": False,
        "local_llm_configured": False,
        "current_provider": getattr(config, "AI_PROVIDER", "deepseek"),
        "template_fallback": getattr(config, "AI_TEMPLATE_FALLBACK", False),
    }

    # 检查 API Key
    api_key = getattr(config, "DEEPSEEK_API_KEY", None)
    if api_key:
        status["api_key_configured"] = True

    # 检查本地大模型
    status["local_llm_enabled"] = getattr(config, "AI_LOCAL_LLM_ENABLED", False)
    if getattr(config, "AI_LOCAL_LLM_BASE_URL", None) and getattr(config, "AI_LOCAL_LLM_MODEL", None):
        status["local_llm_configured"] = True

    return status


def test_ai_connection(timeout: int = 10) -> Tuple[bool, str]:
    """
    测试当前 AI 配置是否可用。
    返回 (success: bool, message: str)
    """
    test_prompt = "请用一句话介绍你自己。"
    try:
        result = call_ai_intelligent(test_prompt, timeout=timeout)
        if result and len(result) > 5:
            return True, f"AI 连接测试成功。响应预览: {result[:50]}..."
        return False, "AI 返回内容异常（过短或为空）"
    except Exception as e:
        logger.error(f"AI 连接测试异常: {e}")
        return False, f"AI 连接测试失败: {str(e)}"


# ==================== 额外兼容函数 ====================

def call_ai_with_timeout(prompt: str, system_prompt: str = "",
                        temperature: float = 0.7,
                        timeout: int = 30) -> str:
    """
    call_ai_intelligent 的包装，接受 timeout 参数。
    app.py / ai_helper.py 调用此函数。
    """
    return call_ai_intelligent(prompt, system_prompt, temperature, timeout)


def get_ai_mode() -> str:
    """
    返回当前 AI 模式字符串：
      "api_key"    — 已配置 API Key
      "local_llm"  — 本地大模型已启用
      "template"   — 模板模式（离线/回退）
    """
    config = _get_config()
    if getattr(config, "AI_TEMPLATE_FALLBACK", False):
        return "template"
    if getattr(config, "AI_LOCAL_LLM_ENABLED", False):
        return "local_llm"
    if getattr(config, "DEEPSEEK_API_KEY", None):
        return "api_key"
    return "template"


# AI 模式标签（共享常量，供所有 views 使用）
MODE_LABELS = {
    "api_key": "🔑 API 模式（精准分析）",
    "local_llm": "🖥️ 本地大模型",
    "template": "🏠 本地模板模式",
}


def save_ai_settings(mode: str, local_url: str = None, local_model: str = None):
    """
    保存 AI 设置到运行时配置并持久化到 user_settings.json。
    """
    import config
    import json
    import os as _os

    if mode == "template":
        config.AI_TEMPLATE_FALLBACK = True
        config.AI_LOCAL_LLM_ENABLED = False
    elif mode == "api_key":
        config.AI_TEMPLATE_FALLBACK = False
        config.AI_LOCAL_LLM_ENABLED = False
    elif mode == "local_llm":
        config.AI_TEMPLATE_FALLBACK = False
        config.AI_LOCAL_LLM_ENABLED = True
        if local_url:
            config.AI_LOCAL_LLM_BASE_URL = local_url
        if local_model:
            config.AI_LOCAL_LLM_MODEL = local_model

    # 持久化到 user_settings.json
    us_path = _os.path.join(config.DATA_DIR, "user_settings.json")
    us = {}
    if _os.path.exists(us_path):
        try:
            with open(us_path, "r", encoding="utf-8") as f:
                us = json.load(f)
        except Exception:
            us = {}
    us["AI_MODE"] = mode
    us["AI_PROVIDER"] = getattr(config, "AI_PROVIDER", "deepseek")
    if mode == "local_llm":
        if local_url:
            us["AI_LOCAL_LLM_BASE_URL"] = local_url
        if local_model:
            us["AI_LOCAL_LLM_MODEL"] = local_model
    _os.makedirs(_os.path.dirname(us_path), exist_ok=True)
    with open(us_path, "w", encoding="utf-8") as f:
        json.dump(us, f, ensure_ascii=False, indent=2)

    logger.info(f"AI 设置已保存: mode={mode}")
