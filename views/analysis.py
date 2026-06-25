"""
学情分析页面 — 班级学情分析系统 v6.0
支持三级视图：年级总览 / 班级分析 / 学生排名
"""
import streamlit as st
import pandas as pd
import plotly.express as px
from views._components import student_detail as _student_detail

import config
from modules import data_loader, analyzer


def render(latest_exam_id, all_exam_ids, class_filter, grade_filter=None):
    """渲染学情分析页面（v6.0：支持年级/班级/学生三级）"""
    st.title("📊 学情分析")

    if latest_exam_id is None:
        st.warning("暂无考试数据")
        return

    # 确定当前 scope
    scope = "学生" if class_filter else ("班级" if grade_filter else "年级")

    # 获取数据
    df = data_loader.get_scores_by_exam(latest_exam_id, class_filter)
    if not config.df_ok(df):
        st.warning("没有找到成绩数据")
        return

    subjects = [c for c in df.columns if c not in ["student_id", "student_name", "class"]]

    tabs = ["📋 班级总览", "🏆 学生排名", "📈 分布与趋势", "🔬 高级分析"]
    if not class_filter:
        tabs.insert(1, "📊 年级总览")

    st_tabs = st.tabs(tabs)

    # ===== Tab 1: 班级总览 =====
    with st_tabs[0]:
        overview_stats = analyzer.class_overview(df, subjects, config.FULL_SCORES)
        if config.df_ok(overview_stats):
            total_row = overview_stats[overview_stats["科目"] == "总分"]
            _has_total = config.df_ok(total_row)
            cols = st.columns(4)
            metrics_labels = [
                ("总人数", len(df)),
                ("总分均分", f"{total_row.iloc[0]['平均分']}" if _has_total else "—"),
                ("最高总分", f"{int(total_row.iloc[0]['最高分'])}" if _has_total else "—"),
                ("最低总分", f"{int(total_row.iloc[0]['最低分'])}" if _has_total else "—"),
            ]
            for i, (label, value) in enumerate(metrics_labels):
                with cols[i]:
                    st.metric(label, value)

            st.subheader("各科统计")
            display_cols = ["科目", "满分", "参考人数", "平均分", "最高分", "最低分",
                           "及格率(%)", "优秀率(%)", "不及格人数"]
            available = [c for c in display_cols if c in overview_stats.columns]
            st.dataframe(overview_stats[available], use_container_width=True, hide_index=True)

    tab_idx = 1

    # ===== Tab: 年级总览（仅在年级/班级视图显示） =====
    if not class_filter:
        with st_tabs[tab_idx]:
            tab_idx += 1
            st.subheader("📊 班级横向对比")

            # 获取该年级所有班级的数据
            if grade_filter:
                df_all = data_loader.get_scores_by_exam(latest_exam_id)
                all_classes = [c for c in df_all["class"].unique() if c.startswith(grade_filter)]
                df_all = df_all[df_all["class"].isin(all_classes)]
            else:
                df_all = data_loader.get_scores_by_exam(latest_exam_id)

            valid_s = [s for s in subjects if s in df_all.columns]
            df_all["总分"] = df_all[valid_s].sum(axis=1)
            class_avg = df_all.groupby("class")["总分"].mean().sort_values(ascending=False).reset_index()
            fig_ca = px.bar(
                class_avg, x="class", y="总分",
                text=class_avg["总分"].round(1),
                title="各班总分均分对比",
                color="总分",
                color_continuous_scale="greens"
            )
            fig_ca.update_traces(textposition="outside")
            st.plotly_chart(fig_ca, use_container_width=True)

            # 各班优秀率/及格率对比
            st.subheader("各班优秀率/及格率对比")
            rate_rows = []
            for cls in class_avg["class"]:
                cls_df = df_all[df_all["class"] == cls]
                cls_total = cls_df["总分"]
                full_sum = sum(config.FULL_SCORES.get(s, 100) for s in valid_s)
                rate_rows.append({
                    "班级": cls,
                    "优秀率(%)": round((cls_total > full_sum * 0.85).sum() / len(cls_total) * 100, 1),
                    "及格率(%)": round((cls_total > full_sum * 0.60).sum() / len(cls_total) * 100, 1),
                })
            st.dataframe(pd.DataFrame(rate_rows), use_container_width=True, hide_index=True)

            # 各科班级对比热力图
            heat_rows = []
            for cls in class_avg["class"]:
                cls_df = df_all[df_all["class"] == cls]
                row = {"班级": cls}
                for s in valid_s:
                    row[s] = round(cls_df[s].astype(float).mean(), 1)
                heat_rows.append(row)
            if heat_rows:
                heat_df = pd.DataFrame(heat_rows).set_index("班级")
                fig_heat = px.imshow(
                    heat_df, text_auto=".0f",
                    color_continuous_scale="greens",
                    title="各科班级均分对比"
                )
                st.plotly_chart(fig_heat, use_container_width=True)
            else:
                st.info("无班级数据可生成热力图")

    # ===== 学生排名 =====
    with st_tabs[tab_idx]:
        tab_idx += 1
        st.subheader("🏆 学生排名")
        ranking_df = analyzer.student_ranking(df, subjects)
        if not config.df_ok(ranking_df):
            st.info("无排名数据")
        else:
            student_names = ranking_df["student_name"].tolist()
            col_s1, col_s2 = st.columns([3, 1])
            with col_s1:
                selected_stu = st.selectbox(
                    "👤 选择学生查看详细分析",
                    [""] + student_names,
                    key="rank_stu_select"
                )
            with col_s2:
                show_full = st.checkbox("显示全部排名", value=True, key="show_full_rank")

            if selected_stu:
                stu_row = ranking_df[ranking_df["student_name"] == selected_stu].iloc[0]
                stu_id = stu_row.get("student_id", "")
                cols = st.columns(4)
                with cols[0]:
                    st.metric("班级排名", f"第 {int(stu_row['班级排名'])} 名")
                with cols[1]:
                    st.metric("总分", f"{int(stu_row['总分'])}")
                with cols[2]:
                    st.metric("得分率", f"{stu_row['得分率(%)']}%")
                with cols[3]:
                    st.metric("综合评级", stu_row.get("综合评级", "—"))

                stu_row_full = df[df["student_id"] == stu_id]
                if config.df_ok(stu_row_full):
                    _student_detail(stu_row_full.iloc[0], subjects, df, all_exam_ids, show_ai_btn=False)

            if show_full:
                st.caption(f"全部 {len(ranking_df)} 名学生排名")
                st.dataframe(ranking_df, use_container_width=True, hide_index=True)

    # ===== 分布与趋势 =====
    with st_tabs[tab_idx]:
        tab_idx += 1
        st.subheader("📈 分布与趋势")

        # 分数段分布
        sel_subj = st.selectbox("选择科目", subjects, key="dist_subj")
        fs = config.FULL_SCORES.get(sel_subj, 100)
        fig_h = px.histogram(
            df, x=sel_subj, nbins=10,
            title=f"{sel_subj} 分数分布（满分{fs}）",
            color_discrete_sequence=["#2e7d32"]
        )
        st.plotly_chart(fig_h, use_container_width=True)

        # 成绩趋势
        if len(all_exam_ids) >= 2:
            trend_df = analyzer.exam_trend(all_exam_ids, class_filter)
            if config.df_ok(trend_df):
                total_trend = trend_df[trend_df["科目"] == "总分"] if "科目" in trend_df.columns else trend_df
                x_col = "考试" if "考试" in total_trend.columns else "考试名称"
                y_col = "均分" if "均分" in total_trend.columns else "总分均分"
                fig_tr = px.line(
                    total_trend, x=x_col, y=y_col,
                    title="历年总分均分趋势",
                    markers=True, line_shape="spline"
                )
                fig_tr.update_traces(line_color="#2e7d32")
                st.plotly_chart(fig_tr, use_container_width=True)
        else:
            st.info("需要至少2次考试数据")

    # ===== 高级分析 =====
    with st_tabs[tab_idx]:
        st.subheader("🔬 高级分析")
        col_a1, col_a2 = st.columns(2)
        with col_a1:
            st.markdown("**科目相关性矩阵**")
            corr = analyzer.correlation_matrix(df, subjects)
            if corr is not None:
                fig_corr = px.imshow(
                    corr, text_auto=".2f",
                    color_continuous_scale="rdbu_r",
                    title="各科成绩相关性",
                    zmin=-1, zmax=1
                )
                st.plotly_chart(fig_corr, use_container_width=True)

        with col_a2:
            st.markdown("**难度与区分度分析**")
            diff = analyzer.difficulty_analysis(df, subjects)
            if config.df_ok(diff):
                fig_d = px.bar(
                    pd.DataFrame(diff), x="科目", y=["难度系数", "区分度"],
                    barmode="group", title="各科难度与区分度"
                )
                st.plotly_chart(fig_d, use_container_width=True)
