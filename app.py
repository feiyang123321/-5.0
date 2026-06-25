"""
主程序入口 — 班级学情智能分析与预警系统 v5.0
改进：CSS外移、pages/ 模块化、bcrypt安全、配置外部化
"""
import sys, os, socket
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import streamlit as st

import config
from modules import auth, data_loader
from modules import ai_providers
from utils.logger import setup_logger, get_logger

logger = setup_logger()

# ===== 显式初始化 =====
auth.init_auth()
data_loader.init_database()

# ===== 工具函数 =====
def get_local_ip():
    """获取本机局域网 IP，不依赖外部网络"""
    try:
        hostname = socket.gethostname()
        ip = socket.gethostbyname(hostname)
        if not ip.startswith("127."):
            return ip
        # 回退：通过 UDP 连接获取路由 IP（不实际发包）
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0)
        try:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
        finally:
            s.close()
        return ip
    except Exception:
        return "localhost"


def load_css():
    css_path = os.path.join(os.path.dirname(__file__), "static", "style.css")
    if os.path.exists(css_path):
        with open(css_path, "r", encoding="utf-8") as f:
            st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)
    else:
        logger.warning("CSS file not found: %s", css_path)

    # 隐藏 Streamlit 的 "Clear caches" 弹窗和菜单
    st.markdown("""
    <script>
    // 自动关闭 Clear caches 弹窗
    const observer = new MutationObserver(() => {
        document.querySelectorAll('[role="dialog"]').forEach(d => {
            if (d.textContent.includes('caches') || d.textContent.includes('Clear')) {
                d.style.display = 'none';
                const backdrop = document.querySelector('[data-testid="stModalOverlay"]');
                if (backdrop) backdrop.click();
            }
        });
    });
    observer.observe(document.body, { childList: true, subtree: true });
    </script>
    """, unsafe_allow_html=True)


def rating_badge(score_rate):
    level = config.get_rating(score_rate / 100 if score_rate > 1 else score_rate)
    return f'<span class="rating-{level}">{level}</span>'


# ===== Streamlit 页面配置 =====
st.set_page_config(
    page_title=config.PAGE_TITLE,
    page_icon=config.PAGE_ICON,
    layout="wide",
    initial_sidebar_state=config.SIDEBAR_STATE,
    menu_items={
        "Get Help": None,
        "Report a bug": None,
        "About": f"**{config.PAGE_TITLE}** v5.0 | AI-powered Learning Analytics | Local Deployment"
    }
)

load_css()

# ===== Session 状态初始化 =====
for key, default in [
    ("class_filter", "全年级"), ("logged_in", False), ("user_id", None),
    ("username", None), ("user_role", None), ("user_class", None), ("user_display", None),
    ("selected_exam_id", None),
]:
    if key not in st.session_state:
        st.session_state[key] = default

# ===== 首次运行检查 =====
try:
    _users = auth.get_all_users()
    _is_first_run = len(_users) == 0
except Exception:
    _is_first_run = True

if _is_first_run:
    from setup_wizard import render as render_wizard
    render_wizard()
    st.stop()

# ===== 登录页 =====
if not st.session_state["logged_in"]:
    st.markdown("""
    <style>
    .login-container {
        max-width: 420px; margin: 10vh auto 0 auto; padding: 2.5rem 2rem;
        background: white; border-radius: 16px; box-shadow: 0 8px 32px rgba(0,0,0,0.1); text-align: center;
    }
    .login-container h2 { color: #1b5e20; font-size: 1.4rem; margin: 0.5rem 0 0.3rem; }
    .login-container .subtitle { color: #888; font-size: 0.85rem; margin-bottom: 1.5rem; }
    </style>
    """, unsafe_allow_html=True)

    st.markdown(
        '<div class="login-container"><div class="logo-area"><span style="font-size:3rem;">📊</span>'
        f'<h2>班级学情智能分析与预警系统</h2>'
        f'<div class="subtitle">{config.SCHOOL_NAME} | v5.0</div></div></div>',
        unsafe_allow_html=True
    )

    col_a, col_b, col_c = st.columns([1, 2, 1])
    with col_b:
        with st.form("login_form"):
            username = st.text_input("👤 用户名", placeholder="请输入用户名")
            password = st.text_input("🔒 密码", type="password", placeholder="请输入密码")
            submitted = st.form_submit_button("🔓 登 录", type="primary", use_container_width=True)

            if submitted:
                if not username or not password:
                    st.error("请输入用户名和密码")
                else:
                    success, result = auth.authenticate(username.strip(), password)
                    if success:
                        st.session_state["logged_in"] = True
                        st.session_state["user_id"] = result["id"]
                        st.session_state["username"] = result["username"]
                        st.session_state["user_role"] = result["role"]
                        st.session_state["user_class"] = result["class_name"]
                        st.session_state["user_display"] = result["display_name"]
                        if result["role"] in ("student", "teacher") and result["class_name"]:
                            st.session_state["class_filter"] = result["class_name"]
                        st.rerun()
                    else:
                        st.error(result)

    st.stop()

# ===== 已登录 — 侧边栏 =====
r = st.session_state["user_role"]
# 兼容旧角色名
if r == "admin":
    r = "school_admin"

with st.sidebar:
    role_emoji = {"school_admin": "🏫", "grade_admin": "📚", "head_teacher": "👨‍🏫", "teacher": "👩‍🏫", "student": "🎓", "admin": "🔧"}
    role_label = {"school_admin": "学校管理员", "grade_admin": "年级管理员", "head_teacher": "班主任", "teacher": "科任老师", "student": "学生", "admin": "管理员"}
    st.markdown(
        f"<div style='background:rgba(255,255,255,0.12);border-radius:10px;padding:10px 14px;margin-bottom:6px;'>"
        f"<div style='font-size:0.8em;opacity:0.8;'>{role_emoji.get(r,'👤')} {role_label.get(r,r)}</div>"
        f"<div style='font-size:1em;font-weight:600;'>{st.session_state['user_display']}</div></div>",
        unsafe_allow_html=True
    )

    st.markdown(
        f"<div style='padding-top:6px;font-size:1.05em;font-weight:700;line-height:1.3'>"
        f"{config.SCHOOL_NAME}<br>班级学情分析</div>",
        unsafe_allow_html=True
    )
    st.markdown(
        "<div style='text-align:center;font-size:0.78em;opacity:0.8;padding:4px 0 0 0;"
        "border-bottom:1px solid rgba(255,255,255,0.2);margin-bottom:4px;'>"
        "v5.0 · bcrypt安全 · 多层AI · 本地部署 · 数据隐私保护</div>",
        unsafe_allow_html=True
    )
    st.divider()

    # v6.0: 年级选择器（管理角色可见）
    grade_options = ["全年级"] + config.GRADE_LIST
    if "grade_filter" not in st.session_state:
        st.session_state["grade_filter"] = grade_options[0]

    if r in ("school_admin", "grade_admin"):
        if r == "grade_admin":
            ug = st.session_state.get("user_grade", "")
            grade_options = [ug] if ug in config.GRADE_LIST else [config.GRADE_LIST[0]]
        selected_grade = st.selectbox(
            "选择年级", grade_options,
            index=0 if st.session_state["grade_filter"] not in grade_options
                else grade_options.index(st.session_state["grade_filter"]),
            key="grade_selector"
        )
    else:
        selected_grade = st.session_state.get("user_grade", config.GRADE_LIST[0] if config.GRADE_LIST else "")
        st.markdown(f"**📌 当前年级：** {selected_grade}")

    st.session_state["grade_filter"] = selected_grade

    # 班级选择器（不按年级前缀过滤，展示全部实际班级）
    exam_list_sb = data_loader.get_exam_list()
    if config.df_ok(exam_list_sb):
        latest_id_sb = exam_list_sb.iloc[0]["id"]
        db_classes = data_loader.get_class_list(latest_id_sb)

        # v6.0: 不再按年级前缀过滤班级，而是按 exam 表的 grade_name 匹配
        # 这样用户 Excel 中写的任何班级名都能正常显示
        if selected_grade != "全年级" and db_classes:
            # 获取属于该年级的考试
            grade_exam_ids = exam_list_sb[exam_list_sb["grade_name"] == selected_grade]["id"].tolist() if "grade_name" in exam_list_sb.columns else []
            if grade_exam_ids:
                grade_classes = set()
                for eid in grade_exam_ids:
                    grade_classes.update(data_loader.get_class_list(eid))
                if grade_classes:
                    db_classes = sorted(grade_classes)

        if r in ("school_admin", "grade_admin"):
            class_options = ["全年级"] + db_classes if db_classes else ["全年级"]
        elif r in ("head_teacher", "teacher"):
            tc = st.session_state["user_class"]
            class_options = [tc] if tc and tc in db_classes else (db_classes[:1] if db_classes else [""])
        else:
            sc = st.session_state["user_class"]
            class_options = [sc] if sc else (db_classes[:1] if db_classes else ["全年级"])

        if st.session_state["class_filter"] not in class_options:
            st.session_state["class_filter"] = class_options[0]

        if r in ("school_admin", "grade_admin"):
            selected_class = st.selectbox(
                "选择班级", class_options,
                index=class_options.index(st.session_state["class_filter"]) if st.session_state["class_filter"] in class_options else 0,
                key="class_selector"
            )
        else:
            st.markdown(f"**📌 当前班级：** {class_options[0]}")
            selected_class = class_options[0]

        st.session_state["class_filter"] = selected_class
        scope_label = selected_grade + (" · 全年级" if selected_class == "全年级" else f" · {selected_class}")
        st.caption(f"📚 当前查看：{scope_label}")
    else:
        st.session_state["class_filter"] = "全年级"
        st.caption("📭 请先导入数据")
    st.divider()

    # v6.0: 考试选择器（让用户选择分析哪次考试）
    if config.df_ok(exam_list_sb):
        exam_names = [f"{r['exam_name']} ({r['exam_date']})" for _, r in exam_list_sb.iterrows()]
        exam_ids = exam_list_sb["id"].tolist()
        if st.session_state["selected_exam_id"] not in exam_ids:
            st.session_state["selected_exam_id"] = exam_ids[0]
        current_idx = exam_ids.index(st.session_state["selected_exam_id"]) if st.session_state["selected_exam_id"] in exam_ids else 0
        st.selectbox(
            "📅 选择考试", exam_names,
            index=current_idx,
            key="exam_selector_sidebar"
        )
        # 同步到 session_state
        selected_label = st.session_state.get("exam_selector_sidebar", exam_names[0])
        if selected_label in exam_names:
            st.session_state["selected_exam_id"] = exam_ids[exam_names.index(selected_label)]
        st.divider()

    # 导航菜单（v6.0 新角色）
    if r in ("school_admin", "grade_admin"):
        nav_items = ["📥 数据导入", "📊 学情分析", "⚠️ 智能预警", "👤 学情档案", "📤 报告导出", "🤖 AI问答", "⚙️ 系统设置"]
    elif r in ("head_teacher", "teacher"):
        nav_items = ["📊 学情分析", "⚠️ 智能预警", "👤 学情档案", "📤 报告导出", "🤖 AI问答", "⚙️ 系统设置"]
    else:
        nav_items = ["👤 学情档案", "📊 学情分析"]

    page = st.radio("导航菜单", nav_items, index=0)
    st.divider()

    # 系统状态
    try:
        exam_list_sb2 = data_loader.get_exam_list()
        exam_count = len(exam_list_sb2)
        if exam_count > 0:
            latest_id_s = exam_list_sb2.iloc[0]["id"]
            latest_scores = data_loader.get_scores_by_exam(latest_id_s)
            student_count = len(latest_scores)
            class_count = len(data_loader.get_class_list(latest_id_s))
            st.success(f"📊 {exam_count}次考试 | {class_count}个班 | {student_count}人")
        else:
            st.info("📭 暂无数据，请先导入成绩")
    except Exception:
        st.info("📭 暂无数据，请先导入成绩")

    st.divider()
    local_ip = get_local_ip()
    st.caption(f"🌐 局域网访问：http://{local_ip}:{config.SERVER_PORT}")

    st.divider()
    # AI 状态
    ai_mode = ai_providers.get_ai_mode()
    if ai_mode == "api_key":
        st.success("🤖 AI在线（API模式）" if config.DEEPSEEK_API_KEY and config.DEEPSEEK_API_KEY != "YOUR_API_KEY_HERE" else "🤖 AI离线（API Key未配置）")
    elif ai_mode == "local_llm":
        st.success("🖥️ AI在线（本地大模型）")
    else:
        st.info("🏠 AI离线（本地模板模式）")
    st.caption("⚠️ 所有数据仅存本地，不会上传云端")
    st.divider()

    if st.button("🚪 退出登录", use_container_width=True, key="logout_btn"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()


# ===== 学生专属视图 =====
if r == "student":
    from views.profile import render_student_view
    render_student_view()
    # render_student_view() 内部调用 st.stop()，不会到这里


# ===== 公共数据准备 =====
exam_df = data_loader.get_exam_list()
exam_count = len(exam_df)

if exam_count == 0 and page != "📥 数据导入":
    st.warning("📭 暂无数据，请先导入成绩")
    st.stop()

if config.df_ok(exam_df):
    all_exam_ids = exam_df["id"].tolist()
    # v6.0: 使用用户选择的考试，而非默认最新
    active_exam_id = st.session_state.get("selected_exam_id")
    if active_exam_id is None or active_exam_id not in all_exam_ids:
        active_exam_id = all_exam_ids[0]
        st.session_state["selected_exam_id"] = active_exam_id
else:
    active_exam_id = None
    all_exam_ids = []

filter_class = st.session_state.get("class_filter")
filter_grade = st.session_state.get("grade_filter", "全年级")
cf = filter_class if filter_class != "全年级" else None
gf = filter_grade if filter_grade != "全年级" else None


# ===== 页面路由 =====
if page == "📥 数据导入" and r in ("school_admin", "grade_admin"):
    from views.data_import import render as render_data_import
    render_data_import(grade_filter=gf)

elif page == "📊 学情分析":
    from views.analysis import render as render_analysis
    render_analysis(active_exam_id, all_exam_ids, cf, gf)

elif page == "⚠️ 智能预警":
    from views.warning import render as render_warning
    render_warning(active_exam_id, all_exam_ids, cf, gf)

elif page == "👤 学情档案":
    if r == "student":
        pass  # 已在上面处理
    else:
        from views.profile import render as render_profile
        render_profile(active_exam_id, cf, gf)

elif page == "📤 报告导出":
    from views.report import render as render_report
    render_report(active_exam_id, all_exam_ids, cf, gf)

elif page == "🤖 AI问答":
    from views.ai_chat import render as render_ai_chat
    render_ai_chat(active_exam_id, all_exam_ids, cf, gf)

elif page == "⚙️ 系统设置" and r in ("school_admin", "grade_admin", "head_teacher", "teacher"):
    from views.settings import render as render_settings
    render_settings()
