"""
智能预警页面 — 班级学情分析系统 v6.0
支持三级预警：年级级 / 班级级 / 学生级
"""
import streamlit as st
import pandas as pd

import config
from modules import warning, data_loader, analyzer, ai_providers
from modules import ai_helper
from utils.logger import get_logger

logger = get_logger()


def _render_warning_cards(warn_df, color_class, max_show=20):
    """渲染少量预警时用卡片展示"""
    for _, w in warn_df.head(max_show).iterrows():
        st.markdown(
            f'<div class="{color_class}"><b>{w["student_name"]}</b> — '
            f'{w["预警类型"]}：{w["预警描述"]}</div>',
            unsafe_allow_html=True
        )
    if len(warn_df) > max_show:
        st.caption(f"…还有 {len(warn_df) - max_show} 条，请查看下方汇总表")


def _render_warning_table(warn_df):
    """渲染大量预警时用分组表格展示"""
    # 按学生+类型聚合，避免同一学生同类型重复
    if "科目" in warn_df.columns:
        group_cols = ["student_name", "预警类型", "科目"]
    else:
        group_cols = ["student_name", "预警类型"]

    summary = warn_df.groupby(group_cols).size().reset_index(name="条数")
    summary = summary.sort_values("条数", ascending=False)

    # 按预警类型分 tab 显示
    type_names = sorted(summary["预警类型"].unique())
    if len(type_names) > 1:
        type_tabs = st.tabs(type_names)
    else:
        type_tabs = [st.container()]

    for i, tname in enumerate(type_names):
        if len(type_names) > 1:
            sub_df = summary[summary["预警类型"] == tname]
            with type_tabs[i]:
                st.caption(f"共 {len(sub_df)} 名学生，{sub_df['条数'].sum()} 条预警")
                st.dataframe(sub_df.reset_index(drop=True), use_container_width=True, hide_index=True)
        else:
            # 仅一种预警类型时直接展示
            with type_tabs[0]:
                st.dataframe(summary.reset_index(drop=True), use_container_width=True, hide_index=True)


def render(latest_exam_id, all_exam_ids, class_filter, grade_filter=None):
    """渲染智能预警页面（v6.0：支持年级/班级/学生三级）"""
    st.title("⚠️ 智能预警")

    if not all_exam_ids or latest_exam_id is None:
        st.warning("数据不足，无法生成预警")
        return

    # 获取数据
    cf = class_filter
    df_scores = data_loader.get_scores_by_exam(latest_exam_id, cf)
    subjects_list = []
    if config.df_ok(df_scores):
        subjects_list = [c for c in df_scores.columns if c not in ["student_id", "student_name", "class"]]

    with st.spinner("正在检测预警..."):
        warnings_df = warning.run_all_warnings(
            all_exam_ids,
            df_scores if config.df_ok(df_scores) else None,
            subjects_list,
            cf
        )

    if not config.df_ok(warnings_df):
        st.success("✅ 未发现预警！")
        return

    # 统计
    red   = warnings_df[warnings_df["预警等级"] == "红色"]
    yellow = warnings_df[warnings_df["预警等级"] == "黄色"]
    green  = warnings_df[warnings_df["预警等级"] == "绿色"]

    cols = st.columns(3)
    with cols[0]: st.metric("🔴 红色预警", len(red))
    with cols[1]: st.metric("🟡 黄色预警", len(yellow))
    with cols[2]: st.metric("🟢 关注/表扬", len(green))

    # ===== 红色预警：始终详细展示（数量少） =====
    st.subheader(f"🔴 红色预警详情 ({len(red)})")
    if config.df_ok(red):
        _render_warning_cards(red, "warning-red", max_show=50)

        # 补充：红色预警按学生汇总
        st.markdown("**📋 红色预警学生汇总**")
        red_summary = red.groupby(["student_name", "预警类型"]).size().reset_index(name="次数")
        st.dataframe(red_summary.sort_values("次数", ascending=False),
                      use_container_width=True, hide_index=True)
    else:
        st.info("暂无红色预警 ✨")

    # ===== 黄色预警：智能切换展示模式 =====
    st.subheader(f"🟡 黄色预警详情 ({len(yellow)})")
    if config.df_ok(yellow):
        if len(yellow) <= 30:
            # 少量时用卡片展示
            _render_warning_cards(yellow, "warning-yellow", max_show=30)
        else:
            # 大量时用汇总表 + 可展开详情
            st.markdown(f"""<div style='padding:8px 12px;background:#fff8e1;border-radius:8px;
                         border-left:4px solid #f9a825;margin-bottom:12px;'>
                ⚠️ 预警人数较多（{len(yellow)}条），已切换为**分组汇总**模式。
                下表按「学生-预警类型」聚合，可快速定位需关注的学生。</div>""",
                unsafe_allow_html=True)

            # Tab 切换：汇总表 / 全部明细
            t_tab1, t_tab2 = st.tabs(["📊 分组汇总表", "📄 全部明细"])

            with t_tab1:
                # 按学生聚合，显示每人涉及几种预警
                y_grouped = yellow.groupby(["student_name", "预警类型"]).agg(
                    条数=("预警类型", "count"),
                    详情=("预警描述", lambda x: x.iloc[0] if len(x) > 0 else "")
                ).reset_index()
                y_grouped = y_grouped.sort_values("条数", ascending=False)
                st.dataframe(y_grouped, use_container_width=True, hide_index=True)

            with t_tab2:
                show_cols = ["student_name", "预警类型", "预警描述"]
                if "科目" in yellow.columns:
                    show_cols.insert(2, "科目")
                if "个人分数" in yellow.columns:
                    show_cols.extend(["个人分数", "班级均分"])
                avail = [c for c in show_cols if c in yellow.columns]
                st.dataframe(yellow[avail], use_container_width=True, hide_index=True)
    else:
        st.info("暂无黄色预警 ✨")

    # ===== 绿色/进步之星：紧凑列表 =====
    st.subheader(f"🟢 进步之星 ({len(green)})")
    if config.df_ok(green):
        for _, w in green.head(20).iterrows():
            st.markdown(
                f'<div class="warning-green">🌟 <b>{w["student_name"]}</b> — '
                f'{w["预警类型"]}：{w["预警描述"]}</div>',
                unsafe_allow_html=True
            )
        if len(green) > 20:
            st.caption(f"…还有 {len(green) - 20} 位进步之星")
    else:
        st.info("暂无进步数据 🎯")

    # AI 预警分析
    st.divider()
    st.subheader("🤖 AI 预警分析")
    if st.button("生成预警分析报告", type="primary"):
        with st.spinner("AI 分析中..."):
            try:
                overview_df = analyzer.class_overview(df_scores, subjects_list, config.FULL_SCORES) \
                    if config.df_ok(df_scores) else pd.DataFrame()
                exam_list = data_loader.get_exam_list()
                exam_name = ""
                for _, e in exam_list.iterrows():
                    if e["id"] == latest_exam_id:
                        exam_name = e["exam_name"]
                        break
                report = ai_helper.generate_warning_report(warnings_df, overview_df, exam_name)
                st.markdown(report)
            except Exception as e:
                logger.warning("预警分析失败: %s", e, exc_info=True)
                st.warning("AI 服务暂不可用，请检查 AI 设置。")
