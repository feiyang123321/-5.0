"""
共享 UI 组件 — 班级学情分析系统 v6.0
供所有 views 页面复用，避免代码重复
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

import config
from modules import analyzer, ai_helper
from utils.logger import get_logger

logger = get_logger()


def student_detail(stu_row, subjects, df, all_exam_ids=None, show_ai_btn=False):
    """渲染单个学生的详细档案（教师和学生视图共用）"""
    stu_name = stu_row["student_name"]
    stu_id = stu_row.get("student_id", "")
    valid_s = [s for s in subjects if s in df.columns and pd.notna(stu_row.get(s))]
    if not valid_s:
        st.warning("该生无有效科目成绩")
        return

    total_full = sum(config.FULL_SCORES.get(s, 100) for s in valid_s)
    stu_total = sum(float(stu_row[s]) for s in valid_s)
    stu_rate = round(stu_total / total_full * 100, 1) if total_full > 0 else 0
    rating = config.get_rating(stu_rate / 100)
    rating_colors = {"A": "#2e7d32", "B": "#1565c0", "C": "#f9a825", "D": "#c62828"}

    # 概览卡片
    st.markdown(f"""
    <div style="display:flex;gap:12px;flex-wrap:wrap;margin:10px 0;">
        <div style="flex:1;min-width:140px;background:linear-gradient(135deg,#1b5e20,#2e7d32);
             padding:1rem;border-radius:12px;color:white;text-align:center;">
            <div style="font-size:0.85em;opacity:0.9;">总分</div>
            <div style="font-size:1.8em;font-weight:bold;">{stu_total}</div>
        </div>
        <div style="flex:1;min-width:140px;background:linear-gradient(135deg,#2e7d32,#43a047);
             padding:1rem;border-radius:12px;color:white;text-align:center;">
            <div style="font-size:0.85em;opacity:0.9;">得分率</div>
            <div style="font-size:1.8em;font-weight:bold;">{stu_rate}%</div>
        </div>
        <div style="flex:1;min-width:140px;background:{rating_colors.get(rating, '#666')};
             padding:1rem;border-radius:12px;color:white;text-align:center;">
            <div style="font-size:0.85em;opacity:0.9;">综合评级</div>
            <div style="font-size:1.8em;font-weight:bold;">{rating}</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # 各科成绩与班级对比
    st.subheader("📋 各科成绩对比")
    subj_rows = _build_subject_rows(stu_row, valid_s, df)
    st.dataframe(pd.DataFrame(subj_rows), use_container_width=True, hide_index=True)

    # 雷达图 + 强弱科目
    col_r1, col_r2 = st.columns(2)
    with col_r1:
        st.subheader("🎯 得分率雷达图")
        _render_radar_chart(stu_row, valid_s, df, stu_name)

    with col_r2:
        st.subheader("📊 强弱科目")
        _render_strength_bar(subj_rows)

    # 历次考试趋势
    if all_exam_ids and len(all_exam_ids) >= 2 and stu_id:
        st.subheader("📈 历次考试成绩趋势")
        trend_data = analyzer.individual_trend(stu_id, all_exam_ids)
        if config.df_ok(trend_data):
            fig_t = px.line(trend_data, x="考试", y="总分", markers=True,
                            title="总分变化趋势", line_shape="spline")
            fig_t.update_traces(line_color="#2e7d32")
            st.plotly_chart(fig_t, use_container_width=True)

    # AI 学习建议
    if show_ai_btn:
        st.subheader("🤖 AI 学习建议")
        if st.button("生成个性化学习建议", key=f"ai_advice_{stu_id}", type="primary"):
            with st.spinner("正在生成..."):
                try:
                    scores_dict = {s: float(stu_row[s]) for s in valid_s if pd.notna(stu_row.get(s))}
                    class_avg_dict = {s: round(df[s].astype(float).mean(), 1) for s in valid_s}
                    advice = ai_helper.generate_student_advice(
                        stu_name, scores_dict, [], class_avg_dict
                    )
                    st.markdown(advice)
                except Exception as e:
                    logger.warning("AI建议生成失败: %s", e, exc_info=True)
                    st.warning("AI 服务暂时不可用")


def _build_subject_rows(stu_row, valid_s, df):
    """构建科目对比行数据（共享）"""
    subj_rows = []
    for s in valid_s:
        score = float(stu_row[s])
        full = config.FULL_SCORES.get(s, 100)
        rate = round(score / full * 100, 1)
        class_avg = round(df[s].astype(float).mean(), 1)
        diff = round(score - class_avg, 1)
        subj_rows.append({
            "科目": s, "满分": full, "得分": int(score),
            "得分率(%)": rate, "班级均分": class_avg,
            "差值": f"{'+' if diff > 0 else ''}{diff}"
        })
    return subj_rows


def _render_radar_chart(stu_row, valid_s, df, stu_name):
    """渲染得分率雷达图（共享）"""
    radar_vals = [round(float(stu_row[s]) / config.FULL_SCORES.get(s, 100) * 100, 1) for s in valid_s]
    class_radar = [round(df[s].astype(float).mean() / config.FULL_SCORES.get(s, 100) * 100, 1)
                    for s in valid_s]
    fig_r = go.Figure()
    fig_r.add_trace(go.Scatterpolar(
        r=radar_vals + [radar_vals[0]],
        theta=valid_s + [valid_s[0]],
        fill="toself", name=stu_name, line_color="#2e7d32"
    ))
    fig_r.add_trace(go.Scatterpolar(
        r=class_radar + [class_radar[0]],
        theta=valid_s + [valid_s[0]],
        fill="toself", name="班级均分", line_dash="dash"
    ))
    fig_r.update_layout(polar=dict(radialaxis=dict(range=[0, 100])), height=350)
    st.plotly_chart(fig_r, use_container_width=True)


def _render_strength_bar(subj_rows):
    """渲染强弱科目柱状图（共享）"""
    ordered = sorted(subj_rows, key=lambda x: float(x["差值"]), reverse=True)
    fig_b = px.bar(
        pd.DataFrame(ordered), x="科目", y=[float(x["差值"]) for x in ordered],
        text=[x["差值"] for x in ordered],
        color=[float(x["差值"]) for x in ordered],
        color_continuous_scale=["#ffcdd2", "#fff9c4", "#c8e6c9"]
    )
    fig_b.update_traces(textposition="outside")
    fig_b.update_layout(showlegend=False, height=350, coloraxis_showscale=False)
    fig_b.add_hline(y=0, line_dash="dash", line_color="gray")
    st.plotly_chart(fig_b, use_container_width=True)
