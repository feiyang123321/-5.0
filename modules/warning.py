"""
预警模块 - 班级学情智能分析与预警系统 v5.0
全面升级：新增进退步名次预警、学情综合评级、群体性预警、预警趋势
AI辅助开发记录：
  v1.0~v3.0：4种基础预警（滑坡/薄弱/偏科/停滞）+ 进步之星
  v4.0：AI辅助设计扩展预警类型和评级体系
  v5.0：消除 N+1 查询，统一日志，统一评级接口
"""
import pandas as pd
import numpy as np
import sqlite3

from utils.logger import get_logger
from modules import data_loader
import config

logger = get_logger()


# v6.0: _batch_scores 已迁移至 data_loader.batch_scores（共用）
_batch_scores = data_loader.batch_scores


def _fetch_exam_info(conn, exam_ids):
    """一次查询获取考试信息"""
    if not exam_ids:
        return {}
    ph = ",".join(["?"] * len(exam_ids))
    df = pd.read_sql_query(
        f"SELECT id, exam_name, exam_date FROM exams WHERE id IN ({ph})",
        conn, params=list(exam_ids)
    )
    return df.set_index("id").to_dict("index") if not df.empty else {}


def detect_score_decline(exam_ids, threshold=None):
    """
    预警类型1：成绩滑坡检测（红色）
    检测连续2次考试总分下降超过阈值的学生
    v5.0优化：消除 N+1 查询，一次 SQL 批量查询
    """
    if threshold is None:
        threshold = config.WARNING_THRESHOLDS.get("score_drop_pct", 10)

    if len(exam_ids) < 2:
        return pd.DataFrame()

    try:
        conn = sqlite3.connect(config.DB_PATH)
        recent_ids = sorted(exam_ids)[-2:]

        # v5.0: 一次批量查询所有相关考试的成绩
        scores_df = _batch_scores(conn, recent_ids)
        conn.close()

        if scores_df.empty:
            return pd.DataFrame()

        # 按 exam_id 分组处理
        eids = sorted(scores_df["exam_id"].unique())
        if len(eids) < 2:
            return pd.DataFrame()

        prev_df = scores_df[scores_df["exam_id"] == eids[0]]
        curr_df = scores_df[scores_df["exam_id"] == eids[-1]]

        prev_total = prev_df.groupby(["student_id", "student_name"])["score"].sum().reset_index()
        prev_total.columns = ["student_id", "student_name", "prev_total"]

        curr_total = curr_df.groupby(["student_id", "student_name"])["score"].sum().reset_index()
        curr_total.columns = ["student_id", "student_name", "curr_total"]

        merged = pd.merge(prev_total, curr_total, on=["student_id", "student_name"], how="inner")
        if merged.empty:
            return pd.DataFrame()

        merged["change"] = merged["curr_total"] - merged["prev_total"]
        merged["change_pct"] = (merged["change"] / merged["prev_total"] * 100).round(1)

        declined = merged[merged["change_pct"] <= -threshold].copy()
        if declined.empty:
            return pd.DataFrame()

        declined = declined.sort_values("change_pct")
        declined["预警类型"] = "成绩滑坡"
        declined["预警等级"] = "红色"
        declined["预警描述"] = declined.apply(
            lambda r: f"总分下降{abs(r['change_pct'])}%（{int(r['prev_total'])}→{int(r['curr_total'])}，降{abs(int(r['change']))}分）",
            axis=1
        )
        return declined[["student_id", "student_name", "预警类型", "预警等级", "预警描述",
                        "prev_total", "curr_total", "change_pct"]]
    except Exception:
        logger.warning("detect_score_decline 失败", exc_info=True)
        return pd.DataFrame()


def detect_weak_subject(scores_df, subjects, threshold=None):
    """
    预警类型2：单科薄弱检测（黄色）
    """
    if threshold is None:
        threshold = config.WARNING_THRESHOLDS.get("below_avg_pct", 20)

    warnings = []
    for subj in subjects:
        if subj not in scores_df.columns:
            continue
        col_scores = scores_df[subj].dropna().astype(float)
        if len(col_scores) == 0:
            continue
        class_avg = col_scores.mean()
        lower_bound = class_avg * (1 - threshold / 100)

        weak = scores_df[scores_df[subj] < lower_bound][["student_id", "student_name"]].copy()
        if not weak.empty:
            weak["科目"] = subj
            weak["个人分数"] = scores_df.loc[weak.index, subj].astype(float).values
            weak["班级均分"] = round(class_avg, 1)
            weak["差距"] = (weak["个人分数"] - weak["班级均分"]).round(1)
            weak["预警类型"] = "单科薄弱"
            weak["预警等级"] = "黄色"
            weak["预警描述"] = weak.apply(
                lambda r: f"{r['科目']}低于班级均分{abs(r['差距'])}分（{r['个人分数']:.0f} vs {r['班级均分']}）",
                axis=1
            )
            warnings.append(weak)

    if not warnings:
        return pd.DataFrame()
    result = pd.concat(warnings, ignore_index=True)
    return result[["student_id", "student_name", "预警类型", "预警等级", "预警描述",
                    "科目", "个人分数", "班级均分", "差距"]]


def detect_subject_gap(scores_df, subjects, threshold=None):
    """
    预警类型3：偏科严重检测（黄色）
    v5.0增强：使用标准化分差（百分制折算）更公平
    """
    if threshold is None:
        threshold = config.WARNING_THRESHOLDS.get("subject_gap", 30)

    valid_subjects = [s for s in subjects if s in scores_df.columns]
    if len(valid_subjects) < 2:
        return pd.DataFrame()

    df = scores_df.copy()
    for s in valid_subjects:
        full = config.FULL_SCORES.get(s, 100)
        df[f"{s}_pct"] = df[s].astype(float) / full * 100

    pct_cols = [f"{s}_pct" for s in valid_subjects]
    df["最强科"] = df[pct_cols].idxmax(axis=1).str.replace("_pct", "")
    df["最弱科"] = df[pct_cols].idxmin(axis=1).str.replace("_pct", "")
    df["最强分原始"] = df.apply(lambda r: float(r[r["最强科"]]), axis=1)
    df["最弱分原始"] = df.apply(lambda r: float(r[r["最弱科"]]), axis=1)
    df["最强分_pct"] = df[pct_cols].max(axis=1)
    df["最弱分_pct"] = df[pct_cols].min(axis=1)
    df["分差_pct"] = (df["最强分_pct"] - df["最弱分_pct"]).round(1)

    unbalanced = df[df["分差_pct"] >= threshold].copy()
    if unbalanced.empty:
        return pd.DataFrame()

    unbalanced = unbalanced.sort_values("分差_pct", ascending=False)
    unbalanced["预警类型"] = "偏科严重"
    unbalanced["预警等级"] = "黄色"
    unbalanced["预警描述"] = unbalanced.apply(
        lambda r: f"{r['最强科']}({r['最强分原始']:.0f}分,得分率{r['最强分_pct']:.0f}%) "
                  f"与{r['最弱科']}({r['最弱分原始']:.0f}分,得分率{r['最弱分_pct']:.0f}%) "
                  f"差距{r['分差_pct']:.0f}百分点",
        axis=1
    )
    return unbalanced[["student_id", "student_name", "预警类型", "预警等级", "预警描述",
                        "最强科", "最弱科", "分差_pct"]]

def detect_top_stagnation(scores_df, subjects, exam_ids, top_pct=10):
    """
    预警类型4：优秀生停滞检测（绿色）
    v5.0优化：消除 N+1 查询，一次 SQL 批量查询
    """
    if len(exam_ids) < 2:
        return pd.DataFrame()

    try:
        conn = sqlite3.connect(config.DB_PATH)
        recent_ids = sorted(exam_ids)[-2:]

        # v5.0: 一次批量查询所有相关考试的总分
        placeholders = ",".join(["?"] * len(recent_ids))
        all_df = _batch_scores(conn, recent_ids)
        conn.close()

        if all_df.empty:
            return pd.DataFrame()

        exam_totals = {}
        for eid, grp in all_df.groupby("exam_id"):
            totals = grp.groupby(["student_id", "student_name"])["score"].sum().reset_index()
            totals.columns = ["student_id", "student_name", "total"]
            totals["rank"] = totals["total"].rank(ascending=False, method="min").astype(int)
            exam_totals[eid] = totals

        if len(exam_totals) < 2:
            return pd.DataFrame()

        prev = exam_totals[recent_ids[0]]
        curr = exam_totals[recent_ids[1]]

        n_students = len(curr)
        top_n = max(1, int(n_students * top_pct / 100))
        top_students = curr.nsmallest(top_n, "rank")["student_id"].tolist()

        merged = pd.merge(prev, curr, on=["student_id", "student_name"],
                          how="inner", suffixes=("_prev", "_curr"))
        stagnant = merged[merged["student_id"].isin(top_students)].copy()
        if stagnant.empty:
            return pd.DataFrame()

        stagnant["change"] = stagnant["total_curr"] - stagnant["total_prev"]
        stagnant["rank_change"] = stagnant["rank_prev"] - stagnant["rank_curr"]

        stagnant_students = stagnant[(stagnant["change"] <= 0) | (stagnant["rank_change"] <= 0)].copy()
        if stagnant_students.empty:
            return pd.DataFrame()

        stagnant_students = stagnant_students.sort_values("change")
        stagnant_students["预警类型"] = "优秀生停滞"
        stagnant_students["预警等级"] = "绿色"
        stagnant_students["预警描述"] = stagnant_students.apply(
            lambda r: f"总分{r['total_prev']:.0f}→{r['total_curr']:.0f}"
                      f"（{'降' + str(abs(int(r['change']))) + '分' if r['change'] < 0 else '持平'}，"
                      f"排名{r['rank_prev']}→{r['rank_curr']}）",
            axis=1
        )
        return stagnant_students[["student_id", "student_name", "预警类型", "预警等级", "预警描述",
                                   "total_prev", "total_curr", "change", "rank_prev", "rank_curr"]]
    except Exception:
        logger.warning("detect_top_stagnation 失败", exc_info=True)
        return pd.DataFrame()


def detect_rank_change(scores_df, exam_ids, threshold=None):
    """
    v4.0新增 - 预警类型5：名次进退步预警
    v5.0优化：消除 N+1 查询，一次 SQL 批量查询
    """
    if threshold is None:
        threshold = config.WARNING_THRESHOLDS.get("rank_drop_threshold", 10)

    if len(exam_ids) < 2:
        return pd.DataFrame()

    try:
        conn = sqlite3.connect(config.DB_PATH)
        recent_ids = sorted(exam_ids)[-2:]

        # v5.0: 一次批量查询
        all_df = _batch_scores(conn, recent_ids)
        conn.close()

        if all_df.empty:
            return pd.DataFrame()

        exam_ranks = {}
        for eid, grp in all_df.groupby("exam_id"):
            totals = grp.groupby(["student_id", "student_name"])["score"].sum().reset_index()
            totals.columns = ["student_id", "student_name", "total"]
            totals["rank"] = totals["total"].rank(ascending=False, method="min").astype(int)
            totals["n_students"] = len(totals)
            exam_ranks[eid] = totals

        if len(exam_ranks) < 2:
            return pd.DataFrame()

        prev = exam_ranks[recent_ids[0]]
        curr = exam_ranks[recent_ids[1]]

        merged = pd.merge(prev, curr, on=["student_id", "student_name"],
                          how="inner", suffixes=("_prev", "_curr"))
        merged["rank_change"] = merged["rank_prev"] - merged["rank_curr"]
        merged["rank_change_pct"] = (merged["rank_change"] / merged["n_students_prev"] * 100).round(1)

        dropped = merged[merged["rank_change"] <= -threshold].copy()
        dropped["预警类型"] = "名次退步"
        dropped["预警等级"] = "黄色"
        dropped["预警描述"] = (
            "名次后退" +
            dropped["rank_change"].abs().astype(int).astype(str) +
            "名（" +
            dropped["rank_prev"].astype(int).astype(str) +
            "→" +
            dropped["rank_curr"].astype(int).astype(str) +
            "），需关注学习状态"
        )

        rised = merged[merged["rank_change"] >= threshold].copy()
        rised["预警类型"] = "名次进步"
        rised["预警等级"] = "绿色"
        rised["预警描述"] = (
            "名次前进" +
            rised["rank_change"].astype(int).astype(str) +
            "名（" +
            rised["rank_prev"].astype(int).astype(str) +
            "→" +
            rised["rank_curr"].astype(int).astype(str) +
            "），进步显著，值得表扬"
        )

        results = []
        if not dropped.empty:
            results.append(dropped[["student_id", "student_name", "预警类型", "预警等级", "预警描述",
                                 "rank_prev", "rank_curr", "rank_change"]])
        if not rised.empty:
            results.append(rised[["student_id", "student_name", "预警类型", "预警等级", "预警描述",
                               "rank_prev", "rank_curr", "rank_change"]])

        if not results:
            return pd.DataFrame()
        return pd.concat(results, ignore_index=True)
    except Exception:
        logger.warning("detect_rank_change 失败", exc_info=True)
        return pd.DataFrame()



def compute_student_rating(scores_df, subjects):
    """
    v4.0新增：学情综合评级（A/B/C/D四档）
    v5.0优化：使用 config.get_rating() 统一评级接口
    基于总分得分率
    返回DataFrame含每个学生的评级
    """
    if scores_df.empty:
        return pd.DataFrame()

    df = scores_df.copy()
    valid = [s for s in subjects if s in df.columns]
    if not valid:
        return pd.DataFrame()
    total_full = sum(config.FULL_SCORES.get(s, 100) for s in valid)
    df["总分"] = df[valid].sum(axis=1)
    df["得分率(%)"] = (df["总分"] / total_full * 100).round(1)

    # v5.0: 使用统一的 config.get_rating() 接口
    df["综合评级"] = df["得分率(%)"].apply(lambda x: config.get_rating(x / 100))
    return df[["student_id", "student_name", "总分", "得分率(%)", "综合评级"]]


def detect_group_warnings(exam_ids, class_filter=None):
    """
    v4.0新增 - 预警类型6：群体性预警
    v5.0优化：消除 N+1 查询，一次 SQL 批量查询
    检测整班某科目成绩是否出现全面下滑（班级预警，非个人）
    """
    if len(exam_ids) < 2:
        return pd.DataFrame()

    try:
        conn = sqlite3.connect(config.DB_PATH)
        recent_ids = sorted(exam_ids)[-2:]

        # v5.0: 一次批量查询两次考试的成绩
        scores_df = _batch_scores(conn, recent_ids)
        conn.close()

        if scores_df.empty:
            return pd.DataFrame()

        # 计算各班各科均分
        avg_df = scores_df[scores_df["class"] != ""].groupby(["exam_id", "class", "subject"])["score"].mean().reset_index()
        avg_df.columns = ["exam_id", "class", "subject", "avg"]

        eids = sorted(avg_df["exam_id"].unique())
        if len(eids) < 2:
            return pd.DataFrame()

        prev = avg_df[avg_df["exam_id"] == eids[0]][["class", "subject", "avg"]].copy()
        prev.columns = ["class", "subject", "avg_prev"]
        curr = avg_df[avg_df["exam_id"] == eids[-1]][["class", "subject", "avg"]].copy()
        curr.columns = ["class", "subject", "avg_curr"]

        merged = pd.merge(prev, curr, on=["class", "subject"], how="inner")
        if merged.empty:
            return pd.DataFrame()

        merged["下降分"] = merged["avg_prev"] - merged["avg_curr"]
        merged["下降率(%)"] = (merged["下降分"] / merged["avg_prev"] * 100).round(1)

        group_warn = merged[merged["下降率(%)"] >= 5].copy()
        if group_warn.empty:
            return pd.DataFrame()

        group_warn = group_warn.sort_values("下降率(%)", ascending=False)
        group_warn["预警类型"] = "群体性下滑"
        group_warn["预警等级"] = "红色"
        group_warn["预警描述"] = group_warn.apply(
            lambda r: f"{r['class']}的{r['subject']}科均分下降{r['下降分']:.1f}分"
                      f"（{r['avg_prev']:.1f}→{r['avg_curr']:.1f}，降{r['下降率(%)']:.1f}%）",
            axis=1
        )

        if class_filter and class_filter != "全年级":
            group_warn = group_warn[group_warn["class"] == class_filter]

        return group_warn[["class", "subject", "预警类型", "预警等级", "预警描述",
                            "avg_prev", "avg_curr", "下降分", "下降率(%)"]]
    except Exception:
        logger.warning("detect_group_warnings 失败", exc_info=True)
        return pd.DataFrame()


def detect_target_gap(scores_df, subjects, target_scores=None):
    """
    v4.0新增 - 预警类型7：目标差距分析
    v5.0优化：统一日志，无 SQL 查询（DataFrame 输入）
    检测各科成绩与目标分数的差距
    target_scores: 字典 {科目: 目标分数}，默认使用满分的80%
    """
    if target_scores is None:
        target_pct = config.WARNING_THRESHOLDS.get("target_pct", 70)
        target_scores = {s: config.FULL_SCORES.get(s, 100) * target_pct / 100 for s in subjects}

    warnings = []
    df = scores_df.copy()

    for subj in subjects:
        if subj not in df.columns or subj not in target_scores:
            continue
        target = target_scores[subj]
        scores = df[subj].dropna().astype(float)
        if len(scores) == 0:
            continue

        below_target = df[df[subj] < target][["student_id", "student_name"]].copy()
        if below_target.empty:
            continue
        below_target["科目"] = subj
        below_target["个人分数"] = df.loc[below_target.index, subj].astype(float).values
        below_target["目标分数"] = target
        below_target["差距"] = (below_target["个人分数"] - target).round(1)
        below_target["差距率(%)"] = (below_target["差距"] / target * 100).round(1)
        below_target["预警类型"] = "目标差距"
        below_target["预警等级"] = "黄色"
        below_target["预警描述"] = below_target.apply(
            lambda r: f"{r['科目']}{r['个人分数']:.0f}分，距目标{int(r['目标分数'])}分还差{abs(r['差距']):.0f}分",
            axis=1
        )
        warnings.append(below_target)

    if not warnings:
        return pd.DataFrame()
    result = pd.concat(warnings, ignore_index=True)
    return result[["student_id", "student_name", "预警类型", "预警等级", "预警描述",
                    "科目", "个人分数", "目标分数", "差距"]]


def warning_trend(exam_ids):
    """
    v4.0新增：预警趋势数据 — 历次考试的预警人数变化
    v5.0优化：消除 N+1 查询，使用 bulk 查询
    返回按考试排序的预警人数DataFrame
    """
    if len(exam_ids) < 2:
        return pd.DataFrame()

    try:
        conn = sqlite3.connect(config.DB_PATH)
        sorted_ids = sorted(exam_ids)
        exam_info = _fetch_exam_info(conn, sorted_ids)

        rows = []
        for i in range(1, len(sorted_ids)):
            two_ids = sorted_ids[:i+1]
            if len(two_ids) < 2:
                continue

            curr_eid = two_ids[-1]
            info = exam_info.get(curr_eid, {})
            exam_name = info.get("exam_name", f"考试{curr_eid}")
            exam_date = info.get("exam_date", "")

            # v5.0: 一次批量查询最新考试的成绩，转宽格式
            curr_df = _batch_scores(conn, [curr_eid])
            if curr_df.empty:
                continue

            pivot = curr_df.pivot_table(
                index=["student_id", "student_name"],
                columns="subject", values="score", aggfunc="first"
            ).reset_index()
            subj_cols = [c for c in pivot.columns if c not in ["student_id", "student_name"]]
            if not subj_cols:
                continue

            # 运行所有预警
            all_w = run_all_warnings(two_ids, pivot, subj_cols)
            summary = warning_summary(all_w)

            rows.append({
                "考试": exam_name,
                "日期": exam_date,
                "总预警数": summary["total"],
                "红色预警": summary["red"],
                "黄色预警": summary["yellow"],
                "绿色预警": summary["green"],
                "预警学生数": len(get_warning_students(all_w)) if not all_w.empty else 0,
            })

        conn.close()
        return pd.DataFrame(rows)
    except Exception:
        logger.warning("warning_trend 失败", exc_info=True)
        return pd.DataFrame()


def detect_progress_stars(exam_ids, min_improvement=5):
    """
    进步之星检测（v3.0保留）
    v5.0优化：消除 N+1 查询，一次 SQL 批量查询
    """
    if len(exam_ids) < 2:
        return []

    try:
        conn = sqlite3.connect(config.DB_PATH)
        recent_ids = sorted(exam_ids)[-2:]

        # v5.0: 一次批量查询
        all_df = _batch_scores(conn, recent_ids)
        conn.close()

        if all_df.empty:
            return []

        exam_totals = {}
        for eid, grp in all_df.groupby("exam_id"):
            totals = grp.groupby(["student_id", "student_name"])["score"].sum().reset_index()
            totals.columns = ["student_id", "student_name", "total"]
            totals["rank"] = totals["total"].rank(ascending=False, method="min").astype(int)
            exam_totals[eid] = totals

        if len(exam_totals) < 2:
            return []

        prev = exam_totals[recent_ids[0]]
        curr = exam_totals[recent_ids[1]]

        merged = pd.merge(prev, curr, on=["student_id", "student_name"],
                          how="inner", suffixes=("_prev", "_curr"))
        merged["change"] = merged["total_curr"] - merged["total_prev"]
        merged["rank_change"] = merged["rank_prev"] - merged["rank_curr"]

        stars = merged[merged["change"] >= min_improvement].copy()
        stars = stars.sort_values("change", ascending=False)

        return stars[["student_id", "student_name", "total_prev", "total_curr", "change",
                       "rank_prev", "rank_curr", "rank_change"]].to_dict("records")
    except Exception:
        logger.warning("detect_progress_stars 失败", exc_info=True)
        return []


def run_all_warnings(exam_ids, scores_df=None, subjects=None, class_filter=None):
    """
    运行所有预警检测（v5.0：7种预警类型），汇总结果
    v5.0优化：消除 N+1 查询，统一日志
    """
    results = []

    if scores_df is None or subjects is None:
        from modules.data_loader import get_scores_by_exam
        latest_id = sorted(exam_ids)[-1]
        scores_df = get_scores_by_exam(latest_id, class_filter)
        if scores_df.empty:
            logger.info("run_all_warnings: 最新考试无成绩数据")
            return pd.DataFrame()
        subjects = [c for c in scores_df.columns if c not in ["student_id", "student_name", "class"]]

    # 1. 成绩滑坡
    decline = detect_score_decline(exam_ids)
    if not decline.empty:
        if class_filter:
            decline = decline[decline["student_id"].isin(scores_df["student_id"])]
        if not decline.empty:
            results.append(decline)

    # 2. 单科薄弱
    weak = detect_weak_subject(scores_df, subjects)
    if not weak.empty:
        results.append(weak)

    # 3. 偏科严重
    gap = detect_subject_gap(scores_df, subjects)
    if not gap.empty:
        results.append(gap)

    # 4. 优秀生停滞
    stagnant = detect_top_stagnation(scores_df, subjects, exam_ids)
    if not stagnant.empty:
        if class_filter:
            stagnant = stagnant[stagnant["student_id"].isin(scores_df["student_id"])]
        if not stagnant.empty:
            results.append(stagnant)

    # 5. 名次进退步
    rank_warn = detect_rank_change(scores_df, exam_ids)
    if not rank_warn.empty:
        if class_filter:
            rank_warn = rank_warn[rank_warn["student_id"].isin(scores_df["student_id"])]
        if not rank_warn.empty:
            results.append(rank_warn)

    # 6. 群体性下滑
    group_warn = detect_group_warnings(exam_ids, class_filter)
    if not group_warn.empty:
        results.append(group_warn)

    # 7. 目标差距
    target_warn = detect_target_gap(scores_df, subjects)
    if not target_warn.empty:
        if class_filter:
            target_warn = target_warn[target_warn["student_id"].isin(scores_df["student_id"])]
        if not target_warn.empty:
            results.append(target_warn)

    if not results:
        return pd.DataFrame()

    all_warnings = pd.concat(results, ignore_index=True)
    # 按预警等级排序
    level_order = {"红色": 0, "黄色": 1, "绿色": 2}
    if "预警等级" in all_warnings.columns:
        all_warnings["_sort"] = all_warnings["预警等级"].map(level_order).fillna(99)
        all_warnings = all_warnings.sort_values("_sort").drop(columns=["_sort"]).reset_index(drop=True)

    logger.info(f"run_all_warnings 完成，共 {len(all_warnings)} 条预警")
    return all_warnings


def warning_summary(warning_df):
    """
    生成预警统计摘要
    v5.0优化：统一日志
    """
    if warning_df is None or warning_df.empty:
        return {
            "total": 0, "red": 0, "yellow": 0, "green": 0, "by_type": {}
        }

    summary = {
        "total": len(warning_df),
        "red": len(warning_df[warning_df["预警等级"] == "红色"]),
        "yellow": len(warning_df[warning_df["预警等级"] == "黄色"]),
        "green": len(warning_df[warning_df["预警等级"] == "绿色"]),
        "by_type": warning_df.groupby("预警类型").size().to_dict() if "预警类型" in warning_df.columns else {}
    }
    logger.debug(f"warning_summary: {summary}")
    return summary


def get_warning_students(warning_df):
    """
    获取所有被预警的学生列表（去重）
    v5.0优化：统一日志
    """
    if warning_df is None or warning_df.empty:
        return pd.DataFrame()

    level_order = {"红色": 0, "黄色": 1, "绿色": 2}

    student_warnings = warning_df.groupby(["student_id", "student_name"]).agg(
        预警数量=("预警类型", "count"),
        最高等级=("预警等级", lambda x: min(x, key=lambda y: level_order.get(y, 99))),
        预警类型列表=("预警类型", lambda x: "、".join(x.unique()))
    ).reset_index()

    student_warnings = student_warnings.sort_values("预警数量", ascending=False)
    logger.debug(f"get_warning_students: {len(student_warnings)} 名学生")
    return student_warnings


# ==================== 向后兼容别名 ====================
# v4.5 函数名兼容
score_decline_detection = detect_score_decline
weak_subject_detection = detect_weak_subject
subject_gap_detection = detect_subject_gap
top_stagnation_detection = detect_top_stagnation
rank_change_detection = detect_rank_change
group_warning_detection = detect_group_warnings
target_gap_detection = detect_target_gap
progress_stars_detection = detect_progress_stars
