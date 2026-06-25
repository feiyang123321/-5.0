"""
配置文件 - 班级学情智能分析与预警系统 v5.0
核心变更：YAML 外部化配置、API Key 加密存储、所有学校信息可配
"""

import os
import sys
from pathlib import Path
import collections.abc


def df_ok(df):
    """安全检查 DataFrame 是否有数据（兼容所有 pandas/Python 版本）。
    Python 3.14 + pandas 中直接用 if df / if df.empty 可能触发 ValueError。
    所有 views 和 modules 应统一使用此函数代替 .empty / len() > 0 判断。
    """
    if df is None:
        return False
    try:
        return len(df) > 0
    except (ValueError, TypeError):
        return True  # 无法判断时视为有数据，交给下游处理


def _load_yaml(path: str) -> dict:
    """加载 YAML 配置（含多文档容错）"""
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read()

    # 方案1：PyYAML
    try:
        import yaml
        data = yaml.safe_load(raw)
        if isinstance(data, list):
            data = data[0] if data else {}
        return data or {}
    except ImportError:
        pass

    # 方案2：手动解析简单 YAML（无 PyYAML 时的回退，支持缩进层级和列表）
    try:
        return _parse_simple_yaml(raw)
    except Exception:
        pass

    # 方案3：尝试 JSON
    import json
    try:
        return json.loads(raw)
    except Exception:
        return {}


def _parse_simple_yaml(text: str) -> dict:
    """纯 Python 手动解析简单 YAML（支持嵌套字典和列表），PyYAML 不可用时的回退方案"""
    result = {}
    stack = [(result, -1)]  # (dict_or_list, indent)

    lines = [ln for ln in text.splitlines()]
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.rstrip()
        indent = len(line) - len(line.lstrip())

        if not stripped or stripped.lstrip().startswith("#"):
            i += 1
            continue

        # 回退栈
        while len(stack) > 1 and stack[-1][1] >= indent:
            stack.pop()

        current = stack[-1][0]

        # 列表项
        if stripped.lstrip().startswith("- "):
            item_val = _yaml_value(stripped.lstrip()[2:].strip())
            if isinstance(current, list):
                current.append(item_val)
            else:
                current = [item_val]
                stack[-1] = (current, indent)
            i += 1
            continue

        # 键值对
        kv = stripped.split(":", 1)
        if len(kv) != 2:
            i += 1
            continue

        key = kv[0].strip()
        val = kv[1].strip()

        if val == "":
            # 空值：可能是嵌套字典或列表，看下一行
            j = i + 1
            while j < n:
                next_line = lines[j]
                ns = next_line.rstrip()
                ni = len(next_line) - len(next_line.lstrip())
                if not ns or ns.lstrip().startswith("#"):
                    j += 1
                    continue
                if ni <= indent:
                    # 同级或更浅，空字典
                    sub = {}
                    current[key] = sub
                    stack.append((sub, indent))
                    break
                if ns.lstrip().startswith("- "):
                    # 列表
                    item_v = _yaml_value(ns.lstrip()[2:].strip())
                    lst = [item_v]
                    current[key] = lst
                    stack.append((lst, indent))
                    i = j  # 跳过已消费的行
                    break
                else:
                    # 嵌套字典
                    sub = {}
                    current[key] = sub
                    stack.append((sub, indent))
                    break
            else:
                # 文件末尾，空字典
                sub = {}
                current[key] = sub
                stack.append((sub, indent))
        elif val.startswith("[") and val.endswith("]"):
            # 一行内列表
            items = [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
            current[key] = items
        else:
            current[key] = _yaml_value(val)

        i += 1

    return result


def _yaml_value(val: str):
    """转换 YAML 标量值为 Python 类型"""
    v = val.strip().strip("'\"")
    if v.lower() in ("true", "yes", "on"):
        return True
    if v.lower() in ("false", "no", "off", "none", "null", ""):
        return False if v.lower() in ("false", "no", "off") else None if v.lower() in ("none", "null", "") else v
    try:
        if "." in v:
            return float(v)
        return int(v)
    except ValueError:
        return v


def _deep_merge(base: dict, override: dict) -> dict:
    """深度合并两个字典"""
    result = dict(base)
    for k, v in override.items():
        if k in result and isinstance(result[k], collections.abc.Mapping) and isinstance(v, collections.abc.Mapping):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def _deep_update(target: dict, source: dict):
    """就地深度更新字典"""
    for k, v in source.items():
        if k in target and isinstance(target[k], dict) and isinstance(v, dict):
            _deep_update(target[k], v)
        else:
            target[k] = v


# ===== 路径计算 =====
_PROJECT_ROOT = Path(__file__).resolve().parent
BASE_DIR = str(_PROJECT_ROOT)
DATA_DIR = os.environ.get("APP_DATA_DIR", str(_PROJECT_ROOT / "data"))
EXPORTS_DIR = os.environ.get("APP_EXPORTS_DIR", str(_PROJECT_ROOT / "exports"))
CONFIG_DIR = str(_PROJECT_ROOT / "config")
TEMPLATES_DIR = str(_PROJECT_ROOT / "templates")
STATIC_DIR = str(_PROJECT_ROOT / "static")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(EXPORTS_DIR, exist_ok=True)

DB_PATH = os.path.join(DATA_DIR, "school.db")
USER_SETTINGS_PATH = os.path.join(DATA_DIR, "user_settings.json")
SECRETS_PATH = os.path.join(DATA_DIR, "secrets.json")

# ===== 加载系统配置 =====
_DEFAULT_YAML_PATH = os.path.join(CONFIG_DIR, "system_settings.yaml")
_USER_YAML_PATH = os.path.join(DATA_DIR, "system_settings.yaml")

_sys_config = {}
if os.path.exists(_DEFAULT_YAML_PATH):
    _sys_config = _load_yaml(_DEFAULT_YAML_PATH)

if os.path.exists(_USER_YAML_PATH):
    _user_config = _load_yaml(_USER_YAML_PATH)
    _sys_config = _deep_merge(_sys_config, _user_config)


def _cfg(key: str, default=None):
    """从嵌套字典取值，key 用 . 分隔，如 'school.name'"""
    d = _sys_config
    for part in key.split("."):
        if isinstance(d, dict) and part in d:
            d = d[part]
        else:
            return default
    return d


def save_system_config(config_dict: dict, user_scope: bool = True):
    """保存系统配置到 YAML 文件"""
    target_path = _USER_YAML_PATH if user_scope else _DEFAULT_YAML_PATH
    os.makedirs(os.path.dirname(target_path), exist_ok=True)

    try:
        import yaml
        with open(target_path, "w", encoding="utf-8") as f:
            yaml.dump(config_dict, f, allow_unicode=True, default_flow_style=False)
    except ImportError:
        import json
        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(config_dict, f, ensure_ascii=False, indent=2)

    _deep_update(_sys_config, config_dict)
    _refresh_cached()


# ===== 学校配置 =====
SCHOOL_NAME = _cfg("school.name", "未命名学校")
SCHOOL_SHORT = _cfg("school.short_name", SCHOOL_NAME)

# ===== 年级/班级配置（v6.0 多年级） =====
_grade_list = _cfg("grades", [{}])
GRADE_LIST = [g.get("name", "") for g in _grade_list if g.get("name")]

# 默认年级（第一个）
_DEFAULT_GRADE = _grade_list[0] if _grade_list else {}
GRADE_NAME = _DEFAULT_GRADE.get("name", "八年级")
CLASS_PREFIX = _DEFAULT_GRADE.get("class_prefix", "八年级")
CLASS_COUNT = _DEFAULT_GRADE.get("class_count", 14)


def get_grade_info(grade_name):
    """获取指定年级的配置信息"""
    for g in _grade_list:
        if g.get("name") == grade_name:
            return g
    return _DEFAULT_GRADE


def get_classes_by_grade(grade_name):
    """获取指定年级的班级列表，如 ['八年级1班', '八年级2班', ...]"""
    gi = get_grade_info(grade_name)
    prefix = gi.get("class_prefix", grade_name)
    count = gi.get("class_count", 1)
    return [f"{prefix}{i}班" for i in range(1, count + 1)]


def get_subjects_by_grade(grade_name):
    """获取指定年级的科目列表 [{name, full_score}, ...]"""
    gi = get_grade_info(grade_name)
    subjs = gi.get("subjects", [])
    if subjs:
        return [(s["name"], s["full_score"]) for s in subjs]
    # 回退到默认科目
    return [(s["name"], s["full_score"]) for s in _DEFAULT_GRADE.get("subjects", [])]


# 全局班级列表（默认年级）
CLASSES = get_classes_by_grade(GRADE_NAME)
DEFAULT_CLASS = "未分班"

# ===== 科目配置（v6.0 默认年级科目，通过 get_subjects_by_grade 按年级取） =====
_subj_pairs = get_subjects_by_grade(GRADE_NAME)
SUBJECTS = [s[0] for s in _subj_pairs]
FULL_SCORES = {s[0]: s[1] for s in _subj_pairs}
TOTAL_FULL_SCORE = sum(FULL_SCORES.values())

# ===== 页面配置 =====
PAGE_TITLE = f"{SCHOOL_NAME} · {_cfg('page.title', '班级学情智能分析与预警系统')}"
PAGE_ICON = _cfg("page.icon", "📊")
SIDEBAR_STATE = _cfg("page.sidebar_state", "expanded")

# ===== AI 配置（密文存储） =====
AI_PROVIDER = _cfg("ai.provider", "deepseek")
AI_MODEL = _cfg("ai.model", "deepseek-chat")
AI_BASE_URL = _cfg("ai.base_url", "https://api.deepseek.com")
AI_LOCAL_LLM_BASE_URL = _cfg("ai.local_llm_base_url", "")
AI_LOCAL_LLM_MODEL = _cfg("ai.local_llm_model", "")
AI_LOCAL_LLM_ENABLED = _cfg("ai.local_llm_enabled", False)
AI_TEMPLATE_FALLBACK = _cfg("ai.template_fallback", False)

# API Key: 从加密文件读取 > 原始 .env > 环境变量
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", AI_BASE_URL)
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", AI_MODEL)

if not DEEPSEEK_API_KEY and os.path.exists(SECRETS_PATH):
    try:
        from utils.crypto import decrypt_api_key
        import json
        with open(SECRETS_PATH, "r") as f:
            secrets = json.load(f)
        stored = secrets.get("api_keys", {}).get("deepseek", "")
        if stored:
            DEEPSEEK_API_KEY = decrypt_api_key(stored)
    except Exception:
        pass

if not DEEPSEEK_API_KEY:
    _ENV_FILE = os.path.join(str(_PROJECT_ROOT), ".env")
    if os.path.exists(_ENV_FILE):
        with open(_ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("DEEPSEEK_API_KEY="):
                    DEEPSEEK_API_KEY = line.split("=", 1)[1].strip().strip('"').strip("'")
                    break

# ===== 预警/评级配置（v6.0 扩展三级预警参数） =====
WARNING_THRESHOLDS = {
    # 学生级
    "score_drop_pct": _cfg("warning.score_drop_pct", 10),
    "below_avg_pct": _cfg("warning.below_avg_pct", 28),
    "subject_gap": _cfg("warning.subject_gap", 35),
    "rank_drop_threshold": _cfg("warning.rank_drop_threshold", 15),
    "rank_rise_threshold": _cfg("warning.rank_rise_threshold", 10),
    "top_stagnation_pct": _cfg("warning.top_stagnation_pct", 20),
    "target_gap": _cfg("warning.target_gap", 15),
    # 班级级（新增）
    "class_avg_drop_pct": _cfg("warning.class_avg_drop_pct", 5),
    "class_vs_grade_pct": _cfg("warning.class_vs_grade_pct", 10),
    "class_polarization_threshold": _cfg("warning.class_polarization_threshold", 25),
    # 年级级（新增）
    "grade_avg_drop_pct": _cfg("warning.grade_avg_drop_pct", 3),
}

RATING_THRESHOLDS = {
    "A": _cfg("rating.A", 0.85),
    "B": _cfg("rating.B", 0.70),
    "C": _cfg("rating.C", 0.60),
}

SCORE_LEVELS = {
    "优秀": _cfg("score_levels.优秀", 0.85),
    "良好": _cfg("score_levels.良好", 0.70),
    "及格": _cfg("score_levels.及格", 0.60),
    "不及格": _cfg("score_levels.不及格", 0.00),
}

# ===== 隐私/服务器 =====
AUTO_ANONYMIZE = _cfg("privacy.auto_anonymize", True)
SHOW_RANK_TO_STUDENT = _cfg("privacy.show_rank_to_student", False)
SERVER_HOST = _cfg("server.host", "0.0.0.0")
SERVER_PORT = _cfg("server.port", 8501)

# ===== 默认管理员 =====
DEFAULT_ADMIN_USERNAME = "admin"
TEACHER_NAME = _cfg("school.teacher_name", "")

# 保存一份默认值副本（用于恢复默认）
_DEFAULT_FULL_SCORES = dict(FULL_SCORES)
_DEFAULT_RATING_THRESHOLDS = dict(RATING_THRESHOLDS)
_DEFAULT_WARNING_THRESHOLDS = dict(WARNING_THRESHOLDS)
_DEFAULT_SCORE_LEVELS = dict(SCORE_LEVELS)
_DEFAULT_SUBJECTS = list(SUBJECTS)


def load_user_settings():
    """从 user_settings.json 加载用户自定义设置，覆盖默认配置"""
    global FULL_SCORES, RATING_THRESHOLDS, WARNING_THRESHOLDS, SCORE_LEVELS, SUBJECTS
    global DEEPSEEK_BASE_URL, DEEPSEEK_MODEL, AI_PROVIDER  # v6.0: AI 配置持久化
    global AI_TEMPLATE_FALLBACK, AI_LOCAL_LLM_ENABLED
    global AI_LOCAL_LLM_BASE_URL, AI_LOCAL_LLM_MODEL  # 本地大模型配置
    from utils.logger import get_logger
    logger = get_logger()

    if not os.path.exists(USER_SETTINGS_PATH):
        return

    try:
        import json
        with open(USER_SETTINGS_PATH, "r", encoding="utf-8") as f:
            settings = json.load(f)

        if "FULL_SCORES" in settings and isinstance(settings["FULL_SCORES"], dict):
            FULL_SCORES = settings["FULL_SCORES"]
        if "RATING_THRESHOLDS" in settings and isinstance(settings["RATING_THRESHOLDS"], dict):
            RATING_THRESHOLDS = settings["RATING_THRESHOLDS"]
        if "WARNING_THRESHOLDS" in settings and isinstance(settings["WARNING_THRESHOLDS"], dict):
            WARNING_THRESHOLDS = settings["WARNING_THRESHOLDS"]
        if "SCORE_LEVELS" in settings and isinstance(settings["SCORE_LEVELS"], dict):
            SCORE_LEVELS = settings["SCORE_LEVELS"]
        if "SUBJECTS" in settings and isinstance(settings["SUBJECTS"], list):
            SUBJECTS = settings["SUBJECTS"]
        if "AI_BASE_URL" in settings and settings["AI_BASE_URL"]:
            DEEPSEEK_BASE_URL = settings["AI_BASE_URL"]
        if "AI_MODEL" in settings and settings["AI_MODEL"]:
            DEEPSEEK_MODEL = settings["AI_MODEL"]
        if "AI_LOCAL_LLM_BASE_URL" in settings and settings["AI_LOCAL_LLM_BASE_URL"]:
            AI_LOCAL_LLM_BASE_URL = settings["AI_LOCAL_LLM_BASE_URL"]
        if "AI_LOCAL_LLM_MODEL" in settings and settings["AI_LOCAL_LLM_MODEL"]:
            AI_LOCAL_LLM_MODEL = settings["AI_LOCAL_LLM_MODEL"]
        if "AI_MODE" in settings and settings["AI_MODE"]:
            mode = settings["AI_MODE"]
            if mode == "template":
                AI_TEMPLATE_FALLBACK = True
                AI_LOCAL_LLM_ENABLED = False
            elif mode == "api_key":
                AI_TEMPLATE_FALLBACK = False
                AI_LOCAL_LLM_ENABLED = False
            elif mode == "local_llm":
                AI_TEMPLATE_FALLBACK = False
                AI_LOCAL_LLM_ENABLED = True
        if "AI_PROVIDER" in settings and settings["AI_PROVIDER"]:
            AI_PROVIDER = settings["AI_PROVIDER"]
    except Exception:
        logger.warning("user_settings.json 解析失败，使用默认值", exc_info=True)


def save_user_settings(settings_dict):
    """保存用户设置到 JSON 文件，立即生效"""
    import json
    os.makedirs(os.path.dirname(USER_SETTINGS_PATH), exist_ok=True)
    with open(USER_SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(settings_dict, f, ensure_ascii=False, indent=2)
    load_user_settings()


def reset_user_settings():
    """重置为默认设置"""
    global FULL_SCORES, RATING_THRESHOLDS, WARNING_THRESHOLDS, SCORE_LEVELS, SUBJECTS
    FULL_SCORES = dict(_DEFAULT_FULL_SCORES)
    RATING_THRESHOLDS = dict(_DEFAULT_RATING_THRESHOLDS)
    WARNING_THRESHOLDS = dict(_DEFAULT_WARNING_THRESHOLDS)
    SCORE_LEVELS = dict(_DEFAULT_SCORE_LEVELS)
    SUBJECTS = list(_DEFAULT_SUBJECTS)
    if os.path.exists(USER_SETTINGS_PATH):
        os.remove(USER_SETTINGS_PATH)


def _refresh_cached():
    """刷新所有缓存的配置值（界面修改后调用）"""
    global GRADE_NAME, CLASS_PREFIX, CLASS_COUNT, CLASSES, SUBJECTS, FULL_SCORES
    global WARNING_THRESHOLDS, RATING_THRESHOLDS, SCORE_LEVELS
    global PAGE_TITLE, SCHOOL_NAME, TEACHER_NAME, TOTAL_FULL_SCORE
    global _grade_list, GRADE_LIST  # v6.0: 也刷新年级列表

    # v6.0: 从 _sys_config 重新加载年级列表
    _grade_list = _cfg("grades", [{}])
    GRADE_LIST = [g.get("name", "") for g in _grade_list if g.get("name")]

    _g = _grade_list[0] if _grade_list else {}
    GRADE_NAME = _g.get("name", "八年级")
    CLASS_PREFIX = _g.get("class_prefix", "八年级")
    CLASS_COUNT = _g.get("class_count", 14)
    CLASSES[:] = [f"{CLASS_PREFIX}{i}班" for i in range(1, CLASS_COUNT + 1)]

    _s = _g.get("subjects", [])
    if _s:
        SUBJECTS[:] = [s["name"] for s in _s]
        FULL_SCORES.clear()
        FULL_SCORES.update({s["name"]: s["full_score"] for s in _s})

    TOTAL_FULL_SCORE = sum(FULL_SCORES.values())
    SCHOOL_NAME = _cfg("school.name", SCHOOL_NAME)
    TEACHER_NAME = _cfg("school.teacher_name", "")
    PAGE_TITLE = f"{SCHOOL_NAME} · {_cfg('page.title', '学情分析系统')}"


def get_rating(score_rate: float) -> str:
    """统一评级函数：根据得分率返回 A/B/C/D"""
    for level in ("A", "B", "C"):
        if score_rate >= RATING_THRESHOLDS.get(level, 0):
            return level
    return "D"


def get_level_label(score_rate: float) -> str:
    """根据得分率返回等级标签（优秀/良好/及格/不及格）"""
    for label in ("优秀", "良好", "及格"):
        if score_rate >= SCORE_LEVELS.get(label, 0):
            return label
    return "不及格"


# 启动时自动加载用户设置
load_user_settings()
