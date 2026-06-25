"""
系统设置页面 — 班级学情分析系统 v5.0
用户管理(5角色)、年级管理、学科管理(可增删)、预警规则(11参数)、AI设置
"""
import streamlit as st
import os
import json
import pandas as pd

import config
from modules import auth, ai_providers
from utils.crypto import encrypt_api_key
from utils.logger import get_logger

logger = get_logger()


def render():
    """渲染系统设置页面"""
    st.title("⚙️ 系统设置")

    tabs_sys = st.tabs(["👥 用户管理", "📚 年级管理", "📐 学科管理", "🎚️ 预警规则", "🏫 学校信息", "🤖 AI设置"])

    user_role = st.session_state.get("user_role", "student")

    # ===== Tab 1: 用户管理 =====
    with tabs_sys[0]:
        st.subheader("➕ 创建用户")

        # v6.0: 5角色选择
        role_options = ["school_admin", "grade_admin", "head_teacher", "teacher", "student"]
        role_names = {
            "school_admin": "🏫 学校管理员",
            "grade_admin": "📚 年级管理员",
            "head_teacher": "👨‍🏫 班主任",
            "teacher": "👩‍🏫 科任老师",
            "student": "🎓 学生",
        }

        col_c1, col_c2 = st.columns(2)
        with col_c1:
            new_username = st.text_input("用户名", key="new_user")
            new_password = st.text_input("密码", type="password", key="new_pwd")
            new_display = st.text_input("显示名称", key="new_disp")
        with col_c2:
            new_role = st.selectbox(
                "角色", role_options, key="new_role",
                format_func=lambda x: role_names.get(x, x)
            )
            # 年级选择（grade_admin 必选）
            if new_role == "grade_admin":
                new_grade = st.selectbox("绑定年级", config.GRADE_LIST, key="new_grade")
            else:
                new_grade = ""
                if new_role in ("head_teacher", "teacher", "student"):
                    grade_opts = config.GRADE_LIST
                    new_grade = st.selectbox("年级", grade_opts, key="new_grade_opt")

            # 班级选择
            if new_role in ("head_teacher", "teacher", "student"):
                if new_grade:
                    cls_opts = config.get_classes_by_grade(new_grade)
                else:
                    cls_opts = []
                    for g in config.GRADE_LIST:
                        cls_opts.extend(config.get_classes_by_grade(g))
                if not cls_opts:
                    cls_opts = config.CLASSES
                new_class = st.selectbox("班级", cls_opts, key="new_class")
            else:
                new_class = ""

        if st.button("➕ 创建用户", type="primary"):
            if not new_username.strip() or not new_password:
                st.error("用户名和密码不能为空")
            else:
                success, msg = auth.create_user(
                    new_username.strip(), new_password, new_role,
                    new_display.strip() or new_username.strip(),
                    grade_name=new_grade, class_name=new_class
                )
                (st.success(msg) if success else st.error(msg))
                if success:
                    st.rerun()

        st.divider()
        st.subheader("📋 用户列表")
        users = auth.get_all_users()
        if users:
            role_map = {
                "school_admin": "🏫 学校管理员", "grade_admin": "📚 年级管理员",
                "head_teacher": "👨‍🏫 班主任", "teacher": "👩‍🏫 科任老师",
                "student": "🎓 学生", "admin": "🔧 管理员",
            }
            users_df = pd.DataFrame(users)
            users_df["角色"] = users_df["role"].map(role_map)
            users_df["状态"] = users_df["is_active"].apply(lambda x: "✅ 正常" if x else "🚫 禁用")
            display_cols = ["username", "display_name", "角色", "grade_name", "class_name", "状态", "created_at"]
            rename_map = {
                "display_name": "显示名称", "grade_name": "年级",
                "class_name": "班级", "created_at": "创建时间"
            }
            avail = [c for c in display_cols if c in users_df.columns]
            st.dataframe(
                users_df[avail].rename(columns=rename_map),
                use_container_width=True, hide_index=True
            )

            # 用户操作（仅学校管理员可以删除/编辑）
            if user_role == "school_admin":
                st.divider()
                st.subheader("🔧 用户操作")
                col_d1, col_d2 = st.columns(2)
                with col_d1:
                    del_user_id = st.number_input("用户ID", min_value=1, step=1, key="del_uid")
                    if st.button("🗑️ 删除用户", type="secondary"):
                        ok, msg = auth.delete_user(int(del_user_id))
                        (st.success(msg) if ok else st.error(msg))
                        if ok:
                            st.rerun()

    # ===== Tab 2: 年级管理 =====
    with tabs_sys[1]:
        if user_role != "school_admin":
            st.info("仅学校管理员可管理年级")
        else:
            st.subheader("📚 年级管理")

            # 现有年级表格
            grade_rows = []
            for g in config._grade_list:
                if g.get("name"):
                    count = g.get("class_count", 0)
                    subj_count = len(g.get("subjects", []))
                    grade_rows.append({"年级": g["name"], "班级前缀": g.get("class_prefix", ""),
                                       "班级数": count, "科目数": subj_count})
            if grade_rows:
                st.dataframe(pd.DataFrame(grade_rows), use_container_width=True, hide_index=True)

            st.divider()

            # 编辑现有年级
            st.subheader("✏️ 编辑年级")
            edit_grade = st.selectbox("选择要编辑的年级", config.GRADE_LIST, key="edit_grade")
            if edit_grade:
                gi = config.get_grade_info(edit_grade)
                col_eg1, col_eg2, col_eg3 = st.columns(3)
                with col_eg1:
                    new_prefix_val = st.text_input(
                        "班级前缀", value=gi.get("class_prefix", edit_grade), key="edit_grade_prefix"
                    )
                with col_eg2:
                    new_class_count_val = st.number_input(
                        "班级数量", min_value=1, max_value=30,
                        value=int(gi.get("class_count", 14)), key="edit_grade_count"
                    )
                with col_eg3:
                    st.caption("修改后点击保存")

                if st.button("💾 保存年级修改", type="primary"):
                    updated_grades = []
                    for g in config._grade_list:
                        if g.get("name") == edit_grade:
                            new_g = dict(g)
                            new_g["class_prefix"] = new_prefix_val
                            new_g["class_count"] = new_class_count_val
                            updated_grades.append(new_g)
                        else:
                            updated_grades.append(g)
                    config.save_system_config({"grades": updated_grades})
                    st.success(f"✅ 年级「{edit_grade}」已更新")
                    st.rerun()

            st.divider()

            # 新增年级
            st.subheader("➕ 添加年级")
            col_g1, col_g2, col_g3 = st.columns(3)
            with col_g1:
                new_grade_name = st.text_input("年级名称", placeholder="如：七年级", key="new_grade_name")
            with col_g2:
                new_grade_prefix = st.text_input("班级前缀", placeholder="如：七年级", key="new_grade_prefix")
            with col_g3:
                new_grade_count = st.number_input("班级数量", min_value=1, max_value=30, value=14, key="new_grade_count")

            if st.button("💾 添加年级", type="primary"):
                if new_grade_name and new_grade_prefix:
                    new_g = {
                        "name": new_grade_name,
                        "class_prefix": new_grade_prefix,
                        "class_count": new_grade_count,
                        "subjects": config._DEFAULT_GRADE.get("subjects", [])
                    }
                    updated_grades = [g for g in config._grade_list if g.get("name")] + [new_g]
                    config.save_system_config({"grades": updated_grades})
                    st.success(f"✅ 年级「{new_grade_name}」已添加")
                    st.rerun()
                else:
                    st.error("请填写年级名称和班级前缀")

            # 删除年级
            if config._grade_list:
                st.subheader("🗑️ 删除年级")
                del_grade = st.selectbox("选择要删除的年级", config.GRADE_LIST, key="del_grade")
                if st.button("🗑️ 确认删除", type="secondary"):
                    updated = [g for g in config._grade_list if g.get("name") != del_grade]
                    config.save_system_config({"grades": updated})
                    st.success(f"✅ 年级「{del_grade}」已删除")
                    st.rerun()

    # ===== Tab 3: 学科管理 =====
    with tabs_sys[2]:
        st.subheader("📐 学科管理")

        # 选择年级
        sel_grade = st.selectbox("选择年级", config.GRADE_LIST, key="subj_grade")
        gi = config.get_grade_info(sel_grade)
        subj_list = gi.get("subjects", [])

        st.caption(f"当前年级：{sel_grade} — {len(subj_list)} 科")

        # 现有科目 + 满分编辑
        if subj_list:
            header_cols = st.columns([3, 2, 2, 2])
            header_cols[0].markdown("**科目**")
            header_cols[1].markdown("**满分**")
            header_cols[2].markdown("**操作**")

        new_full_scores = {}
        for i, s in enumerate(subj_list):
            col_s1, col_s2, col_s3, _ = st.columns([3, 2, 2, 2])
            with col_s1:
                st.text(s["name"])
            with col_s2:
                new_val = st.number_input(
                    "满分", value=s["full_score"], min_value=1, max_value=300, step=5,
                    key=f"fs_{sel_grade}_{i}", label_visibility="collapsed"
                )
                new_full_scores[s["name"]] = new_val
            with col_s3:
                if st.button("🗑️", key=f"del_subj_{sel_grade}_{i}"):
                    updated_subjs = [x for j, x in enumerate(subj_list) if j != i]
                    _save_grade_subjects(sel_grade, updated_subjs, new_full_scores)
                    st.success(f"✅ 已删除「{s['name']}」")
                    st.rerun()

        if st.button("💾 保存满分修改", type="primary"):
            updated = [{**s, "full_score": new_full_scores.get(s["name"], s["full_score"])} for s in subj_list]
            _save_grade_subjects(sel_grade, updated, new_full_scores)
            st.success("✅ 满分已保存")
            st.rerun()

        # 新增科目
        st.divider()
        st.subheader("➕ 添加科目")
        col_a1, col_a2 = st.columns(2)
        with col_a1:
            new_subj_name = st.text_input("学科名称", key="new_subj_name", placeholder="如：信息技术")
        with col_a2:
            new_subj_score = st.number_input("满分", min_value=1, max_value=300, value=100, step=5, key="new_subj_score")

        if st.button("➕ 添加", type="secondary"):
            if new_subj_name and new_subj_name not in [s["name"] for s in subj_list]:
                updated = subj_list + [{"name": new_subj_name, "full_score": new_subj_score}]
                _save_grade_subjects(sel_grade, updated, {})
                st.success(f"✅ 科目「{new_subj_name}」已添加")
                st.rerun()
            else:
                st.error("学科名称不能为空或重复")

    # ===== Tab 4: 预警规则 =====
    with tabs_sys[3]:
        st.subheader("🎚️ 预警规则配置")
        new_thresholds = {}

        # 学生级预警
        st.markdown("#### 🔴 学生级预警")
        student_params = [
            ("score_drop_pct", "成绩滑坡 — 下降百分比阈值(%)", 1, 50),
            ("below_avg_pct", "薄弱科目 — 低于班级均分百分比(%)", 1, 50),
            ("subject_gap", "偏科检测 — 最强最弱分差(分)", 5, 100),
            ("rank_drop_threshold", "进退步 — 退步名次阈值", 1, 50),
            ("rank_rise_threshold", "进退步 — 进步名次阈值", 1, 50),
            ("top_stagnation_pct", "优秀生停滞 — 检测前 N%", 5, 50),
            ("target_gap", "目标差距 — 差距分数阈值(分)", 5, 50),
        ]
        for key, label, vmin, vmax in student_params:
            col_t1, col_t2 = st.columns([3, 1])
            with col_t1:
                st.caption(label)
            with col_t2:
                new_thresholds[key] = st.number_input(
                    "", value=config.WARNING_THRESHOLDS.get(key, 10),
                    min_value=vmin, max_value=vmax, step=1, key=f"wt_{key}",
                    label_visibility="collapsed"
                )

        # 班级级预警
        st.markdown("#### 🟡 班级级预警")
        class_params = [
            ("class_avg_drop_pct", "班级均分下滑 — 下降阈值(%)", 1, 30),
            ("class_vs_grade_pct", "班级 vs 年级 — 低于年级均分阈值(%)", 1, 30),
            ("class_polarization_threshold", "班级内部分化 — 标准差阈值(分)", 5, 50),
        ]
        for key, label, vmin, vmax in class_params:
            col_t1, col_t2 = st.columns([3, 1])
            with col_t1:
                st.caption(label)
            with col_t2:
                new_thresholds[key] = st.number_input(
                    "", value=config.WARNING_THRESHOLDS.get(key, 10),
                    min_value=vmin, max_value=vmax, step=1, key=f"wt_{key}",
                    label_visibility="collapsed"
                )

        # 年级级预警
        st.markdown("#### 🟠 年级级预警")
        col_t1, col_t2 = st.columns([3, 1])
        with col_t1:
            st.caption("年级横向对比 — 低于全校均分阈值(%)")
        with col_t2:
            new_thresholds["grade_avg_drop_pct"] = st.number_input(
                "", value=config.WARNING_THRESHOLDS.get("grade_avg_drop_pct", 3),
                min_value=1, max_value=20, step=1, key="wt_grade_avg_drop",
                label_visibility="collapsed"
            )

        col_btn1, col_btn2 = st.columns(2)
        with col_btn1:
            if st.button("💾 保存预警规则", type="primary"):
                config.save_user_settings({"WARNING_THRESHOLDS": new_thresholds})
                st.success("✅ 预警规则已保存")
                st.rerun()
        with col_btn2:
            if st.button("🔄 恢复默认", type="secondary"):
                defaults = {
                    "score_drop_pct": 10, "below_avg_pct": 20, "subject_gap": 30,
                    "rank_drop_threshold": 10, "rank_rise_threshold": 10,
                    "top_stagnation_pct": 20, "target_gap": 15,
                    "class_avg_drop_pct": 5, "class_vs_grade_pct": 10,
                    "class_polarization_threshold": 25, "grade_avg_drop_pct": 3,
                }
                config.save_user_settings({"WARNING_THRESHOLDS": defaults})
                st.success("✅ 已恢复默认值")
                st.rerun()

    # ===== Tab 5: 学校信息 =====
    with tabs_sys[4]:
        if user_role != "school_admin":
            st.info("仅学校管理员可修改学校信息")
        else:
            st.subheader("🏫 学校基本信息")

            current_name = config.SCHOOL_NAME
            current_short = getattr(config, "SCHOOL_SHORT", "")
            current_teacher = getattr(config, "TEACHER_NAME", "")

            col1, col2 = st.columns(2)
            with col1:
                new_school_name = st.text_input("学校全称", value=current_name, key="school_name")
            with col2:
                new_school_short = st.text_input("学校简称", value=current_short, key="school_short")

            new_teacher_name = st.text_input(
                "默认教师姓名", value=current_teacher, key="school_teacher",
                help="将显示在导出的报告文档中"
            )

            if st.button("💾 保存学校信息", type="primary"):
                updated_school = {
                    "name": new_school_name,
                    "short_name": new_school_short,
                    "teacher_name": new_teacher_name,
                }
                # 合并现有 school 配置
                current_full = _load_current_yaml()
                current_full["school"] = updated_school
                config.save_system_config(current_full)
                st.success("✅ 学校信息已保存，页面标题已更新")
                st.rerun()

    # ===== Tab 6: AI 设置 =====
    with tabs_sys[5]:
        st.subheader("🤖 AI 模式设置")
        current_mode = ai_providers.get_ai_mode()
        label_list = list(ai_providers.MODE_LABELS.values())
        key_list = list(ai_providers.MODE_LABELS.keys())
        current_idx = key_list.index(current_mode) if current_mode in key_list else 0

        new_mode_label = st.radio("选择AI模式", label_list, index=current_idx)
        new_mode = key_list[label_list.index(new_mode_label)]

        # ===== API 模式：完整配置（Key + Base URL + Model） =====
        if new_mode == "api_key":
            st.markdown("#### 🔑 API 连接配置")

            # Provider 快捷选择
            provider_shortcuts = {
                "deepseek": {"name": "DeepSeek", "url": "https://api.deepseek.com", "model": "deepseek-chat"},
                "openai": {"name": "OpenAI 兼容", "url": "https://api.openai.com/v1", "model": "gpt-4o-mini"},
                "zhipu": {"name": "智谱 GLM", "url": "https://open.bigmodel.cn/api/paas/v4", "model": "glm-4-flash"},
                "qwen": {"name": "通义千问", "url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "model": "qwen-plus"},
                "moonshot": {"name": "Moonshot", "url": "https://api.moonshot.cn/v1", "model": "moonshot-v1-8k"},
                "local": {"name": "本地/自定义", "url": "http://localhost:11434/v1", "model": "llama3"},
            }
            shortcut_names = [v["name"] for v in provider_shortcuts.values()]
            shortcut_keys = list(provider_shortcuts.keys())

            sel_shortcut = st.selectbox("快捷选择服务商", shortcut_names, key="api_provider_shortcut",
                                        help="选择常用服务商自动填充地址和模型")
            sel_key = shortcut_keys[shortcut_names.index(sel_shortcut)]

            shortcut_info = provider_shortcuts[sel_key]

            # API Key
            masked = ""
            if config.DEEPSEEK_API_KEY and config.DEEPSEEK_API_KEY != "YOUR_API_KEY_HERE":
                masked = config.DEEPSEEK_API_KEY[:8] + "..." if len(config.DEEPSEEK_API_KEY) > 8 else "***"
            api_key_input = st.text_input(
                "API Key",
                value=masked,
                type="password", key="api_key_input",
                placeholder="sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
            )

            # Base URL
            current_base = getattr(config, "DEEPSEEK_BASE_URL", shortcut_info["url"])
            if sel_shortcut != "local":
                api_base_url = st.text_input(
                    "Base URL（API地址）",
                    value=shortcut_info["url"] if not current_base else current_base,
                    key="api_base_url",
                    placeholder="https://api.deepseek.com"
                )
            else:
                api_base_url = st.text_input(
                    "Base URL（API地址）",
                    value=current_base or shortcut_info["url"],
                    key="api_base_url",
                    placeholder="http://localhost:11434/v1"
                )

            # Model
            current_model = getattr(config, "DEEPSEEK_MODEL", shortcut_info["model"])
            api_model = st.text_input(
                "Model（模型名称）",
                value=current_model or shortcut_info["model"],
                key="api_model",
                placeholder=shortcut_info["model"]
            )

            if st.button("💾 保存API配置", type="primary"):
                key_val = st.session_state.get("api_key_input", "")
                base_val = st.session_state.get("api_base_url", "")
                model_val = st.session_state.get("api_model", "")

                # 保存 API Key（加密）
                if key_val and key_val != masked:
                    secrets_path = os.path.join(config.DATA_DIR, "secrets.json")
                    secrets = {}
                    if os.path.exists(secrets_path):
                        with open(secrets_path, "r") as f:
                            secrets = json.load(f)
                    secrets.setdefault("api_keys", {})["deepseek"] = encrypt_api_key(key_val)
                    with open(secrets_path, "w") as f:
                        json.dump(secrets, f)

                # 保存 Base URL 和 Model 到 user_settings.json
                import json as _j
                us_path = os.path.join(config.DATA_DIR, "user_settings.json")
                us = {}
                if os.path.exists(us_path):
                    with open(us_path, "r", encoding="utf-8") as f:
                        us = _j.load(f)
                us["AI_BASE_URL"] = base_val
                us["AI_MODEL"] = model_val
                with open(us_path, "w", encoding="utf-8") as f:
                    _j.dump(us, f, ensure_ascii=False, indent=2)

                # 更新运行时配置
                config.DEEPSEEK_API_KEY = key_val if key_val and key_val != masked else config.DEEPSEEK_API_KEY
                config.DEEPSEEK_BASE_URL = base_val
                config.DEEPSEEK_MODEL = model_val
                config.AI_TEMPLATE_FALLBACK = False
                st.success("✅ API 配置已保存")
                st.rerun()

        # ===== 本地大模型模式：URL + 模型 =====
        if new_mode == "local_llm":
            st.markdown("#### 🖥️ 本地大模型连接")
            st.info("💡 支持 Ollama、vLLM 等 OpenAI 兼容接口。请确保本地大模型服务已启动。")

            current_local_url = getattr(config, "AI_LOCAL_LLM_BASE_URL", "") or "http://172.16.50.72:11434/v1"
            current_local_model = getattr(config, "AI_LOCAL_LLM_MODEL", "") or "qwen2.5:7b"

            local_url = st.text_input(
                "Base URL（模型服务地址）",
                value=current_local_url,
                key="local_llm_url",
                placeholder="http://172.16.50.72:11434/v1",
                help="Ollama 默认地址为 http://localhost:11434/v1"
            )
            local_model = st.text_input(
                "Model（模型名称）",
                value=current_local_model,
                key="local_llm_model",
                placeholder="qwen2.5:7b",
                help="请填写 Ollama 中已拉取的模型名称，如 qwen2.5:7b"
            )

            if st.button("💾 保存本地模型配置", type="primary"):
                config.AI_LOCAL_LLM_BASE_URL = local_url
                config.AI_LOCAL_LLM_MODEL = local_model
                ai_providers.save_ai_settings("local_llm", local_url, local_model)
                st.success("✅ 本地大模型配置已保存")
                st.rerun()

        if st.button("💾 确认模式", type="primary"):
            ai_providers.save_ai_settings(new_mode)
            st.success("✅ AI 模式已设置")
            st.rerun()


def _save_grade_subjects(grade_name, subjects, full_scores):
    """保存某个年级的科目配置到 system_settings.yaml"""
    updated_grades = []
    for g in config._grade_list:
        if g.get("name") == grade_name:
            new_g = dict(g)
            new_g["subjects"] = subjects
            updated_grades.append(new_g)
        else:
            updated_grades.append(g)
    config.save_system_config({"grades": updated_grades})


def _load_current_yaml():
    """加载当前完整的 system_settings.yaml 配置"""
    import os as _os
    user_path = _os.path.join(config.DATA_DIR, "system_settings.yaml")
    default_path = _os.path.join(config.CONFIG_DIR, "system_settings.yaml")

    if _os.path.exists(user_path):
        return config._load_yaml(user_path)
    elif _os.path.exists(default_path):
        return config._load_yaml(default_path)
    return {}
