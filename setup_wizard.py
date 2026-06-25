"""
首次配置向导 — 班级学情分析系统 v5.0
在首次运行时自动弹出，引导用户完成学校配置。
从 app.py 调用 render() 函数。
"""
import os
import streamlit as st
import pandas as pd
from pathlib import Path

import config
from modules import auth
from utils.logger import get_logger

logger = get_logger()

DEFAULT_SUBJECTS = ["语文", "数学", "英语", "物理", "化学", "生物", "历史", "地理", "道德与法治"]
DEFAULT_FULL_SCORES = {"语文": 120, "数学": 120, "英语": 120, "物理": 100,
                      "化学": 100, "生物": 100, "历史": 100, "地理": 100,
                      "道德与法治": 100}


def render():
    """
    渲染首次配置向导。
    完成后创建 config/system_settings.yaml 并初始化数据库。
    """
    st.title("🚀 欢迎使用班级学情分析系统 v5.0")
    st.caption("首次运行配置向导 — 请按照以下步骤完成学校信息配置")

    steps = ["学校信息", "年级与班级", "科目设置", "管理员账号", "确认并保存"]
    if "wizard_step" not in st.session_state:
        st.session_state["wizard_step"] = 0
    step = st.session_state["wizard_step"]

    st.progress((step + 1) / len(steps), text=f"步骤 {step + 1}/{len(steps)}：{steps[step]}")

    # ===== Step 0: 学校信息 =====
    if step == 0:
        st.subheader("① 学校信息")
        school_name = st.text_input(
            "学校名称",
            value=st.session_state.get("wiz_school", "汉中市南郑区中所中学"),
            placeholder="请输入学校全称"
        )
        st.session_state["wiz_school"] = school_name

        if st.button("下一步 ➡️", type="primary"):
            if not school_name.strip():
                st.error("请输入学校名称")
            else:
                st.session_state["wizard_step"] = 1
                st.rerun()

    # ===== Step 1: 年级与班级 =====
    elif step == 1:
        st.subheader("② 年级与班级设置")
        col1, col2, col3 = st.columns(3)
        with col1:
            grade_name = st.text_input(
                "年级名称",
                value=st.session_state.get("wiz_grade", "八年级")
            )
        with col2:
            class_count = st.number_input(
                "班级数量",
                min_value=1, max_value=30, step=1,
                value=st.session_state.get("wiz_class_count", 14)
            )
        with col3:
            class_prefix = st.text_input(
                "班级前缀",
                value=st.session_state.get("wiz_prefix", "八年级")
            )
        st.session_state["wiz_grade"] = grade_name
        st.session_state["wiz_class_count"] = int(class_count)
        st.session_state["wiz_prefix"] = class_prefix

        st.caption(f"将创建：{class_prefix}1班 ~ {class_prefix}{int(class_count)}班")

        col_b1, col_b2 = st.columns(2)
        with col_b1:
            if st.button("⬅️ 上一步"):
                st.session_state["wizard_step"] = 0
                st.rerun()
        with col_b2:
            if st.button("下一步 ➡️", type="primary"):
                st.session_state["wizard_step"] = 2
                st.rerun()

    # ===== Step 2: 科目设置 =====
    elif step == 2:
        st.subheader("③ 科目与满分设置")
        st.caption("可以添加、删除科目，并设置每个科目的满分值。")

        if "wiz_subjects" not in st.session_state:
            st.session_state["wiz_subjects"] = list(DEFAULT_SUBJECTS)
            st.session_state["wiz_scores"] = dict(DEFAULT_FULL_SCORES)

        subjects = st.session_state["wiz_subjects"]
        scores   = st.session_state["wiz_scores"]

        # 显示当前科目
        for i, subj in enumerate(subjects):
            col1, col2, col3 = st.columns([3, 2, 1])
            with col1:
                new_name = st.text_input(f"科目{i+1}", value=subj, key=f"wiz_subj_{i}")
                subjects[i] = new_name
            with col2:
                scores[new_name] = st.number_input(
                    "满分", min_value=1, max_value=300, step=5,
                    value=scores.get(new_name, 100), key=f"wiz_score_{i}"
                )
            with col3:
                if st.button("🗑️", key=f"wiz_del_{i}"):
                    subjects.pop(i)
                    st.rerun()

        st.session_state["wiz_subjects"] = subjects
        st.session_state["wiz_scores"]   = scores

        if st.button("➕ 添加科目", type="secondary"):
            subjects.append("新科目")
            st.rerun()

        col_b1, col_b2 = st.columns(2)
        with col_b1:
            if st.button("⬅️ 上一步"):
                st.session_state["wizard_step"] = 1
                st.rerun()
        with col_b2:
            if st.button("下一步 ➡️", type="primary"):
                st.session_state["wizard_step"] = 3
                st.rerun()

    # ===== Step 3: 管理员账号 =====
    elif step == 3:
        st.subheader("④ 管理员账号设置")
        st.caption("系统需要一个管理员账号来管理用户和配置。")

        col1, col2 = st.columns(2)
        with col1:
            admin_user = st.text_input(
                "管理员用户名",
                value=st.session_state.get("wiz_admin_user", "admin")
            )
        with col2:
            admin_pass = st.text_input(
                "管理员密码",
                type="password",
                value=st.session_state.get("wiz_admin_pass", ""),
                placeholder="建议设置强密码"
            )

        st.session_state["wiz_admin_user"] = admin_user
        st.session_state["wiz_admin_pass"] = admin_pass

        col_b1, col_b2 = st.columns(2)
        with col_b1:
            if st.button("⬅️ 上一步"):
                st.session_state["wizard_step"] = 2
                st.rerun()
        with col_b2:
            if st.button("下一步 ➡️", type="primary"):
                if not admin_user.strip():
                    st.error("请输入管理员用户名")
                elif not admin_pass:
                    st.error("请输入管理员密码")
                else:
                    st.session_state["wizard_step"] = 4
                    st.rerun()

    # ===== Step 4: 确认并保存 =====
    elif step == 4:
        st.subheader("⑤ 确认配置并保存")
        st.caption("请确认以下配置信息，确认无误后点击「保存配置」")

        school_name   = st.session_state.get("wiz_school", "")
        grade_name   = st.session_state.get("wiz_grade", "八年级")
        class_count  = st.session_state.get("wiz_class_count", 14)
        class_prefix = st.session_state.get("wiz_prefix", "八年级")
        subjects      = st.session_state.get("wiz_subjects", DEFAULT_SUBJECTS)
        scores        = st.session_state.get("wiz_scores", DEFAULT_FULL_SCORES)
        admin_user   = st.session_state.get("wiz_admin_user", "admin")

        summary = pd.DataFrame([
            {"配置项": "学校名称", "值": school_name},
            {"配置项": "年级",     "值": grade_name},
            {"配置项": "班级数量", "值": f"{class_count} 个"},
            {"配置项": "班级格式", "值": f"{class_prefix}X班"},
            {"配置项": "科目数量", "值": f"{len(subjects)} 个"},
            {"配置项": "管理员",   "值": admin_user},
        ])
        st.dataframe(summary, use_container_width=True, hide_index=True)

        st.subheader("科目列表")
        subj_df = pd.DataFrame([
            {"科目": s, "满分": scores.get(s, 100)} for s in subjects
        ])
        st.dataframe(subj_df, use_container_width=True, hide_index=True)

        col_b1, col_b2 = st.columns(2)
        with col_b1:
            if st.button("⬅️ 上一步"):
                st.session_state["wizard_step"] = 3
                st.rerun()
        with col_b2:
            if st.button("💾 保存配置并初始化", type="primary"):
                do_save_config(
                    school_name, grade_name, class_count, class_prefix,
                    subjects, scores, admin_user,
                    st.session_state.get("wiz_admin_pass", "")
                )
                st.success("✅ 配置完成！正在重启应用...")
                # 清除 wizard 状态，进入登录页
                for k in list(st.session_state.keys()):
                    if k.startswith("wiz_") or k == "wizard_step":
                        del st.session_state[k]
                st.rerun()

    st.stop()


def do_save_config(school_name, grade_name, class_count, class_prefix,
                   subjects, scores, admin_user, admin_pass):
    """保存配置并初始化数据库"""
    import yaml

    # 1. 构建 system_settings.yaml
    settings = {
        "school": {
            "name": school_name,
            "logo_path": "",
        },
        "grades": [
            {
                "name": grade_name,
                "class_prefix": class_prefix,
                "class_count": int(class_count),
                "subjects": [
                    {"name": s, "full_score": int(scores.get(s, 100))}
                    for s in subjects
                ],
            }
        ],
        "features": {
            "show_rank_to_student": False,
            "enable_ai": True,
            "enable_free_ai": True,
            "auto_backup": True,
        },
    }

    config_dir  = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config")
    yaml_path   = os.path.join(config_dir, "system_settings.yaml")
    os.makedirs(config_dir, exist_ok=True)

    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.dump(settings, f, allow_unicode=True, default_flow_style=False)

    logger.info("已保存系统配置: %s", yaml_path)

    # 2. 重载配置
    import importlib
    importlib.reload(config)

    # 3. 确保数据库已初始化（表结构）
    auth.init_auth()
    from modules import data_loader
    data_loader.init_database()

    # 4. 创建管理员用户
    if admin_user and admin_pass:
        success, msg = auth.create_user(
            admin_user.strip(), admin_pass, "admin", "系统管理员", ""
        )
        if success:
            logger.info("已创建管理员账号: %s", admin_user)
        else:
            logger.warning("创建管理员账号失败: %s", msg)

    st.success(f"✅ 配置已保存至 {yaml_path}")
    st.success(f"✅ 管理员账号「{admin_user}」已创建")
