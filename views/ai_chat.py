"""
AI 问答页面 — 班级学情分析系统 v6.0
支持三级 scope：学生 / 班级 / 年级
"""
import streamlit as st
import pandas as pd

import config
from modules import ai_helper, ai_providers, data_loader, analyzer, warning
from utils.logger import get_logger

logger = get_logger()


def render(latest_exam_id, all_exam_ids, class_filter, grade_filter=None):
    """渲染 AI 问答页面（v6.0：支持年级/班级/学生三级）"""
    st.title("🤖 AI 问答")
    st.markdown("基于当前成绩数据，向 AI 提问")

    # 显示当前 AI 模式
    ai_mode = ai_providers.get_ai_mode()
    st.caption(f"当前模式：{ai_providers.MODE_LABELS.get(ai_mode, ai_mode)}")

    # v6.0: 问答范围选择
    scope = st.radio(
        "📊 问答范围",
        ["🎓 学生", "🏫 班级", "🏛️ 年级"],
        horizontal=True,
        key="ai_scope"
    )
    scope_type = "student" if "学生" in scope else ("class" if "班级" in scope else "grade")

    # 根据范围准备数据
    cf = class_filter
    df_scores = data_loader.get_scores_by_exam(latest_exam_id, cf)
    subjects_list = [c for c in df_scores.columns if c not in ["student_id", "student_name", "class"]] if config.df_ok(df_scores) else []

    # 获取考试名称
    exam_name = ""
    exam_list = data_loader.get_exam_list()
    if config.df_ok(exam_list):
        for _, e in exam_list.iterrows():
            if e["id"] == latest_exam_id:
                exam_name = e["exam_name"]
                break

    # ===== 学生级别 =====
    selected_student = None
    if scope_type == "student":
        if config.df_ok(df_scores):
            student_list = sorted(df_scores["student_name"].unique().tolist())
            sel = st.selectbox("👤 选择学生", student_list, key="sel_stu_ai")
            if sel:
                selected_student = sel

    # ===== 班级级别 =====
    if scope_type == "class":
        if cf:
            st.info(f"📌 当前分析班级：**{cf}**")
        else:
            st.warning("请先在侧边栏选择一个班级")

    # ===== 年级级别 =====
    if scope_type == "grade":
        if grade_filter:
            st.info(f"📌 当前分析年级：**{grade_filter}**（含所有班级）")
        else:
            st.warning("请先在侧边栏选择一个年级")

    # 问题输入
    placeholders = {
        "student": "例如：这个学生有哪些薄弱科目？如何提升？",
        "class": "例如：班级整体情况如何？哪个科目最需要加强？",
        "grade": "例如：各班级横向对比如何？哪个班进步最大？",
    }
    question = st.text_area(
        "输入问题",
        placeholder=placeholders.get(scope_type, "请输入问题...")
    )

    if st.button("提问", type="primary") and question.strip():
        with st.spinner("AI 思考中..."):
            try:
                overview_df = pd.DataFrame()
                ranking_df = pd.DataFrame()
                warnings_df = pd.DataFrame()

                if scope_type == "student":
                    # 学生级别：注入个人数据到问题
                    overview_df = analyzer.class_overview(df_scores, subjects_list, config.FULL_SCORES) if config.df_ok(df_scores) else pd.DataFrame()
                    ranking_df = analyzer.student_ranking(df_scores, subjects_list) if config.df_ok(df_scores) else pd.DataFrame()
                    if all_exam_ids and config.df_ok(df_scores):
                        warnings_df = warning.run_all_warnings(all_exam_ids, df_scores, subjects_list, cf)

                    if selected_student:
                        stu_row = df_scores[df_scores["student_name"] == selected_student].iloc[0]
                        stu_scores_str = ""
                        for s in subjects_list:
                            if pd.notna(stu_row.get(s)):
                                score = float(stu_row[s])
                                full = config.FULL_SCORES.get(s, 100)
                                rate = round(score / full * 100, 1)
                                class_avg = round(df_scores[s].astype(float).mean(), 1)
                                stu_scores_str += f"- {s}: {int(score)}/{full} (得分率{rate}%, 班级均分{class_avg})\n"

                        stu_rank_info = ranking_df[ranking_df["student_name"] == selected_student]
                        rank_str = ""
                        if config.df_ok(stu_rank_info):
                            r = stu_rank_info.iloc[0]
                            rank_str = f"班级排名: 第{int(r['班级排名'])}名, 总分: {int(r['总分'])}, 得分率: {r['得分率(%)']}%, 综合评级: {r.get('综合评级', '—')}"

                        question = f"""【学生信息】
姓名: {selected_student}
班级: {stu_row.get('class', '—')}
{rank_str}

各科成绩:
{stu_scores_str}

【问题】
{question}"""

                    answer = ai_helper.answer_teacher_question(
                        question, overview_df, ranking_df, warnings_df, exam_name
                    )

                elif scope_type == "class":
                    # 班级级别
                    if not cf or not config.df_ok(df_scores):
                        st.warning("请先选择班级")
                        return

                    overview_df = analyzer.class_overview(df_scores, subjects_list, config.FULL_SCORES)
                    ranking_df = analyzer.student_ranking(df_scores, subjects_list)
                    if all_exam_ids:
                        warnings_df = warning.run_all_warnings(all_exam_ids, df_scores, subjects_list, cf)

                    # 构建班级上下文
                    class_ctx = _build_class_context(overview_df, ranking_df, cf, exam_name)
                    question = f"""{class_ctx}

【问题】
{question}"""

                    answer = ai_helper.answer_teacher_question(
                        question, overview_df, ranking_df, warnings_df, exam_name
                    )

                elif scope_type == "grade":
                    # 年级级别：汇总所有班级数据
                    if not grade_filter:
                        st.warning("请先选择年级")
                        return

                    all_scores = data_loader.get_scores_by_exam(latest_exam_id)
                    if not config.df_ok(all_scores):
                        st.warning("暂无成绩数据")
                        return

                    # 按年级过滤
                    exam_info = exam_list[exam_list["id"] == latest_exam_id]
                    exam_grade = exam_info.iloc[0]["grade_name"] if config.df_ok(exam_info) and "grade_name" in exam_info.columns else grade_filter

                    # 获取该年级所有班级
                    grade_prefix = config.get_grade_info(grade_filter).get("class_prefix", grade_filter)
                    all_classes = sorted(all_scores["class"].unique().tolist())
                    grade_classes = [c for c in all_classes if c.startswith(grade_prefix)]
                    grade_scores = all_scores[all_scores["class"].isin(grade_classes)]

                    if grade_scores.empty:
                        st.warning(f"年级「{grade_filter}」暂无数据")
                        return

                    # 各班级概况
                    per_class_summary = []
                    for cls in grade_classes:
                        cls_df = grade_scores[grade_scores["class"] == cls]
                        if cls_df.empty:
                            continue
                        cls_ov = analyzer.class_overview(cls_df, subjects_list, config.FULL_SCORES)
                        total_row = cls_ov[cls_ov["科目"] == "总分"]
                        if config.df_ok(total_row):
                            t = total_row.iloc[0]
                            per_class_summary.append({
                                "班级": cls,
                                "人数": int(t["参考人数"]),
                                "均分": t["平均分"],
                                "及格率": t["及格率(%)"],
                                "优秀率": t["优秀率(%)"],
                                "最高": int(t["最高分"]),
                                "最低": int(t["最低分"]),
                            })

                    # 年级总览
                    grade_overview = analyzer.class_overview(grade_scores, subjects_list, config.FULL_SCORES)
                    if all_exam_ids:
                        warnings_df = warning.run_all_warnings(all_exam_ids, grade_scores, subjects_list, None)

                    # 构建年级上下文
                    grade_ctx = _build_grade_context(grade_overview, per_class_summary, grade_filter, exam_name)
                    question = f"""{grade_ctx}

【问题】
{question}"""

                    # 调用年级级别问答
                    answer = ai_helper.answer_grade_question(
                        question, grade_overview, per_class_summary, warnings_df, exam_name
                    )

                st.markdown("### 📝 回答")
                st.markdown(answer)
            except Exception as e:
                logger.warning("AI问答失败: %s", e, exc_info=True)
                st.error(f"AI 服务异常：{e}")


def _build_class_context(overview_df, ranking_df, class_name, exam_name):
    """构建班级级别的数据上下文"""
    lines = [f"**考试：{exam_name} | 班级：{class_name}**\n"]

    if config.df_ok(overview_df):
        total_rows = overview_df[overview_df["科目"] == "总分"]
        if not total_rows.empty:
            t = total_rows.iloc[0]
            lines.append(f"参考人数：{int(t['参考人数'])}人，总分均分：{t['平均分']}分（满分{int(t['满分'])}分）")
            lines.append(f"及格率：{t['及格率(%)']}%，优秀率：{t['优秀率(%)']}%，最高{int(t['最高分'])}分，最低{int(t['最低分'])}分\n")

        subj_rows = overview_df[overview_df["科目"] != "总分"]
        if not subj_rows.empty:
            lines.append("各科均分：")
            for _, r in subj_rows.iterrows():
                lines.append(f"  - {r['科目']}：均分{r['平均分']}分，及格率{r['及格率(%)']}%")

    # 排名前5和后5
    if config.df_ok(ranking_df):
        top5 = ranking_df.head(5)
        bottom5 = ranking_df.tail(5)
        lines.append(f"\n前5名：{', '.join(top5['student_name'].tolist())}")
        lines.append(f"后5名：{', '.join(bottom5['student_name'].tolist())}")

    return "\n".join(lines)


def _build_grade_context(grade_overview, per_class_summary, grade_name, exam_name):
    """构建年级级别的数据上下文"""
    lines = [f"**考试：{exam_name} | 年级：{grade_name}**\n"]

    # 年级总览
    if config.df_ok(grade_overview):
        total_rows = grade_overview[grade_overview["科目"] == "总分"]
        if not total_rows.empty:
            t = total_rows.iloc[0]
            lines.append(f"全年级{len(per_class_summary)}个班，共{int(t['参考人数'])}人参考")
            lines.append(f"年级总分均分：{t['平均分']}分，及格率：{t['及格率(%)']}%，优秀率：{t['优秀率(%)']}%")
            lines.append(f"最高{int(t['最高分'])}分，最低{int(t['最低分'])}分\n")

    # 各班对比
    if per_class_summary:
        lines.append("各班总分对比：")
        for cs in per_class_summary:
            lines.append(f"  - {cs['班级']}：{cs['人数']}人，均分{cs['均分']}分，及格率{cs['及格率']}%，优秀率{cs['优秀率']}%")

    return "\n".join(lines)
