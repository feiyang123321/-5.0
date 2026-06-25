"""
成绩分析模块 - 班级学情智能分析与预警系统 v5.0
全面升级：新增高级统计分析、百分等级、箱线图数据、相关性分析等
消除 N+1 查询模式，使用批量 SQL + pandas 分组处理

AI辅助开发记录（含v4.0升级）：
  v1.0~v3.0：基础统计分析
  v4.0：AI辅助设计高级分析函数（相关性矩阵、百分等级、贡献率、正态检验）
  v5.0：消除 N+1 查询，统一日志，统一评级接口
"""
import pandas as pd
import numpy as np
import sqlite3

from utils.logger import get_logger
import config

logger = get_logger()


def _exam_info(conn, eids):
    """一次查询获取考试信息"""
    if not eids:
        return {}
    ph = ",".join(["?"] * len(eids))
    df = pd.read_sql_query(
        f"SELECT id, exam_name, exam_date FROM exams WHERE id IN ({ph})",
        conn, params=list(eids))
    return df.set_index("id").to_dict("index") if not df.empty else {}


def get_subject_list(exam_id):
    """获取某次考试包含的所有科目列表"""
    try:
        conn = sqlite3.connect(config.DB_PATH)
        cur = conn.cursor()
        cur.execute(
            "SELECT DISTINCT subject FROM scores WHERE exam_id = ? ORDER BY subject",
            (exam_id,)
        )
        subs = [r[0] for r in cur.fetchall()]
        conn.close()
        return subs
    except Exception:
        logger.warning("get_subject_list 失败: exam_id=%s", exam_id, exc_info=True)
        return []


def get_scores_wide(exam_id, class_filter=None):
    """获取宽格式成绩表（每个学生一行，科目为列）"""
    from modules.data_loader import get_scores_by_exam
    return get_scores_by_exam(exam_id, class_filter)


def class_overview(df, subjects, full_scores=None):
    """
    班级/年级整体分析 — 计算各科和总分的统计指标
    """
    if full_scores is None:
        full_scores = {s: 100 for s in subjects}

    results = []
    df = df.copy()
    valid = [s for s in subjects if s in df.columns]
    df["总分"] = df[valid].sum(axis=1)

    for subj in valid:
        scores = df[subj].dropna().astype(float)
        if len(scores) == 0:
            continue
        full = full_scores.get(subj, 100)
        n = len(scores)
        pct_r = scores.rank(pct=True) * 100
        results.append({
            "科目": subj, "满分": full, "参考人数": n,
            "平均分": round(scores.mean(), 1), "最高分": int(scores.max()),
            "最低分": int(scores.min()), "中位数": round(scores.median(), 1),
            "标准差": round(scores.std(), 1), "偏度": round(scores.skew(), 2),
            "峰度": round(scores.kurtosis(), 2), "平均百分等级": round(pct_r.mean(), 1),
            "优秀率(%)": round(len(scores[scores >= full * 0.85]) / n * 100, 1),
            "良好率(%)": round(len(scores[scores >= full * 0.7]) / n * 100, 1),
            "及格率(%)": round(len(scores[scores >= full * 0.6]) / n * 100, 1),
            "不及格人数": int(len(scores[scores < full * 0.6])),
        })

    total_full = sum(full_scores.get(s, 100) for s in valid)
    ts = df["总分"].dropna().astype(float)
    nt = len(ts)
    if nt > 0:
        pct_rt = ts.rank(pct=True) * 100
        results.append({
            "科目": "总分", "满分": total_full, "参考人数": nt,
            "平均分": round(ts.mean(), 1), "最高分": int(ts.max()),
            "最低分": int(ts.min()), "中位数": round(ts.median(), 1),
            "标准差": round(ts.std(), 1), "偏度": round(ts.skew(), 2),
            "峰度": round(ts.kurtosis(), 2), "平均百分等级": round(pct_rt.mean(), 1),
            "优秀率(%)": round(len(ts[ts >= total_full * 0.85]) / nt * 100, 1),
            "良好率(%)": round(len(ts[ts >= total_full * 0.7]) / nt * 100, 1),
            "及格率(%)": round(len(ts[ts >= total_full * 0.6]) / nt * 100, 1),
            "不及格人数": int(len(ts[ts < total_full * 0.6])),
        })

    return pd.DataFrame(results)


def student_ranking(df, subjects, rank_col="班级排名"):
    """
    学生排名 — 按总分排名
    v5.0: 使用 config.get_rating() 统一评级
    """
    df = df.copy()
    valid = [s for s in subjects if s in df.columns]
    df["总分"] = df[valid].sum(axis=1)
    n = len(df)
    df[rank_col] = df["总分"].rank(method="min", ascending=False).astype(int)
    df["百分等级"] = ((1 - df[rank_col] / n) * 100).round(1)
    tf = sum(config.FULL_SCORES.get(s, 100) for s in valid)
    df["得分率(%)"] = (df["总分"] / tf * 100).round(1)
    df["综合评级"] = df["得分率(%)"].apply(lambda x: config.get_rating(x / 100))
    return df.sort_values(rank_col).reset_index(drop=True)


def score_distribution(df, subject, bins=None):
    """成绩分布统计"""
    scores = df[subject].dropna().astype(float)
    if len(scores) == 0:
        return pd.DataFrame()
    full = config.FULL_SCORES.get(subject, 100)
    n = len(scores)
    if bins is None:
        bins = [
            ("优秀", full * 0.85, full + 1),
            ("良好", full * 0.70, full * 0.85),
            ("及格", full * 0.60, full * 0.70),
            ("不及格", 0, full * 0.60),
        ]
    dist = []
    for label, low, high in bins:
        if label == "优秀":
            cnt = len(scores[(scores >= low) & (scores <= high)])
        else:
            cnt = len(scores[(scores >= low) & (scores < high)])
        dist.append({
            "等级": label, "人数": cnt,
            "占比(%)": round(cnt / n * 100, 1),
            "分数范围": f"{int(low)}-{int(high)}"
        })
    return pd.DataFrame(dist)

def exam_trend(exam_ids, class_filter=None):
    """
    多次考试趋势分析 — 支持按班级过滤
    v5.0优化：消除 N+1 查询，一次 SQL 批量查询所有考试数据
    """
    if not exam_ids:
        return pd.DataFrame()
    try:
        conn = sqlite3.connect(config.DB_PATH)
        exam_info = _exam_info(conn, exam_ids)
        if not exam_info:
            conn.close()
            return pd.DataFrame()

        if class_filter:
            scores_df = pd.read_sql_query(
                "SELECT exam_id, student_id, subject, score "
                "FROM scores WHERE exam_id IN ({}) AND class = ?".format(
                    ",".join(["?"] * len(exam_ids))
                ),
                conn, params=list(exam_ids) + [class_filter]
            )
        else:
            scores_df = pd.read_sql_query(
                "SELECT exam_id, student_id, subject, score "
                "FROM scores WHERE exam_id IN ({})".format(
                    ",".join(["?"] * len(exam_ids))
                ),
                conn, params=list(exam_ids)
            )
        conn.close()

        if scores_df.empty:
            return pd.DataFrame()

        trend_data = []
        for eid, grp in scores_df.groupby("exam_id"):
            if eid not in exam_info:
                continue
            info = exam_info[eid]
            subs = grp["subject"].unique()
            for subj in subs:
                sc = grp[grp["subject"] == subj]["score"].dropna().astype(float)
                if len(sc) == 0:
                    continue
                full = config.FULL_SCORES.get(subj, 100)
                trend_data.append({
                    "考试": info["exam_name"], "日期": info["exam_date"],
                    "科目": subj, "均分": round(sc.mean(), 1),
                    "得分率(%)": round(sc.mean() / full * 100, 1),
                    "最高分": int(sc.max()), "最低分": int(sc.min()),
                    "标准差": round(sc.std(), 1),
                    "及格率(%)": round(len(sc[sc >= full * 0.6]) / len(sc) * 100, 1),
                })
            st = grp.groupby("student_id")["score"].sum().dropna()
            if len(st) > 0:
                tf = sum(config.FULL_SCORES.get(s, 100) for s in subs)
                trend_data.append({
                    "考试": info["exam_name"], "日期": info["exam_date"],
                    "科目": "总分", "均分": round(st.mean(), 1),
                    "得分率(%)": round(st.mean() / tf * 100, 1),
                    "最高分": int(st.max()), "最低分": int(st.min()),
                    "标准差": round(st.std(), 1), "及格率(%)": "-",
                })
        return pd.DataFrame(trend_data)
    except Exception:
        logger.warning("exam_trend 失败: ids=%s", exam_ids, exc_info=True)
        return pd.DataFrame()


def individual_trend(student_id, exam_ids):
    """
    个人成绩趋势
    v5.0优化：消除 N+1 查询，一次 SQL 批量查询
    """
    if not exam_ids:
        return pd.DataFrame()
    try:
        conn = sqlite3.connect(config.DB_PATH)
        exam_info = _exam_info(conn, exam_ids)
        if not exam_info:
            conn.close()
            return pd.DataFrame()
        placeholders = ",".join(["?"] * len(exam_ids))
        scores_df = pd.read_sql_query(
            "SELECT exam_id, subject, score FROM scores "
            "WHERE exam_id IN ({}) AND student_id = ?".format(placeholders),
            conn, params=list(exam_ids) + [student_id]
        )
        conn.close()
        if scores_df.empty:
            return pd.DataFrame()
        rows = []
        for eid, grp in scores_df.groupby("exam_id"):
            if eid not in exam_info:
                continue
            row = {"考试": exam_info[eid]["exam_name"], "学生ID": student_id}
            total = 0
            for _, s in grp.iterrows():
                row[s["subject"]] = s["score"]
                total += s["score"]
            row["总分"] = total
            rows.append(row)
        return pd.DataFrame(rows)
    except Exception:
        logger.warning("individual_trend 失败", exc_info=True)
        return pd.DataFrame()

def individual_trend_detailed(student_id, exam_ids, subjects):
    """
    个人各科详细趋势（含得分率、班级对比）
    v5.0优化：消除 N+1 查询，一次 SQL 批量查询所有数据
    """
    if not exam_ids or not subjects:
        return pd.DataFrame()
    try:
        conn = sqlite3.connect(config.DB_PATH)
        exam_info = _exam_info(conn, exam_ids)
        if not exam_info:
            conn.close()
            return pd.DataFrame()

        placeholders = ",".join(["?"] * len(exam_ids))
        stu_df = pd.read_sql_query(
            "SELECT exam_id, subject, score FROM scores "
            "WHERE exam_id IN ({}) AND student_id = ?".format(placeholders),
            conn, params=list(exam_ids) + [student_id]
        )
        if stu_df.empty:
            conn.close()
            return pd.DataFrame()

        first_id = sorted(exam_ids)[0]
        stu_info_df = pd.read_sql_query(
            "SELECT class FROM scores WHERE exam_id = ? AND student_id = ? LIMIT 1",
            conn, params=(first_id, student_id)
        )
        stu_class = stu_info_df.iloc[0]["class"] if not stu_info_df.empty else ""

        class_df = pd.DataFrame()
        if stu_class:
            class_df = pd.read_sql_query(
                "SELECT exam_id, subject, score FROM scores "
                "WHERE exam_id IN ({}) AND class = ?".format(placeholders),
                conn, params=list(exam_ids) + [stu_class]
            )
        conn.close()

        rows = []
        for eid, grp in stu_df.groupby("exam_id"):
            if eid not in exam_info:
                continue
            info = exam_info[eid]
            cavg = {}
            if not class_df.empty:
                ce = class_df[class_df["exam_id"] == eid]
                if not ce.empty:
                    for sj in subjects:
                        ss = ce[ce["subject"] == sj]["score"].dropna().astype(float)
                        if len(ss) > 0:
                            cavg[sj] = round(ss.mean(), 1)
            row = {"考试": info["exam_name"], "日期": info["exam_date"]}
            total = 0
            for sj in subjects:
                sr = grp[grp["subject"] == sj]
                if not sr.empty and pd.notna(sr.iloc[0]["score"]):
                    sc = float(sr.iloc[0]["score"])
                    row[sj] = sc
                    full = config.FULL_SCORES.get(sj, 100)
                    row[f"{sj}_得分率"] = round(sc / full * 100, 1)
                    row[f"{sj}_班级均分"] = cavg.get(sj)
                    total += sc
                else:
                    row[sj] = None
                    row[f"{sj}_得分率"] = None
                    row[f"{sj}_班级均分"] = None
            tf = sum(config.FULL_SCORES.get(s, 100) for s in subjects)
            row["总分"] = total
            row["得分率(%)"] = round(total / tf * 100, 1) if tf > 0 else 0
            rows.append(row)
        return pd.DataFrame(rows)
    except Exception:
        logger.warning("individual_trend_detailed 失败", exc_info=True)
        return pd.DataFrame()


# ==================== v4.0 新增高级分析函数 ====================

def correlation_matrix(df, subjects):
    """各科成绩相关系数矩阵"""
    return df[subjects].dropna().astype(float).corr().round(2)


def score_distribution_stats(df, subjects):
    """成绩分布高级统计：偏度、峰度、正态性判断"""
    stats = []
    for sj in subjects:
        if sj not in df.columns:
            continue
        scores = df[sj].dropna().astype(float)
        if len(scores) < 3:
            continue
        sk = scores.skew()
        kt = scores.kurtosis()
        norm = ("近似正态" if abs(sk) < 0.5 and abs(kt) < 0.5 else
                 "左偏(高分集中)" if sk < -0.5 else
                 "右偏(低分集中)" if sk > 0.5 else "轻微偏态")
        stats.append({
            "科目": sj, "偏度": round(sk, 2), "峰度": round(kt, 2),
            "偏态描述": ("右偏(低分多)" if sk > 0.5 else
                           "左偏(高分多)" if sk < -0.5 else "基本对称"),
            "峰态描述": ("尖峰(成绩集中)" if kt > 0.5 else
                           "平峰(成绩分散)" if kt < -0.5 else "适中"),
            "正态性判断": norm,
        })
    return pd.DataFrame(stats)


def difficulty_analysis(df, subjects):
    """试题难度/区分度分析"""
    results = []
    for sj in subjects:
        if sj not in df.columns:
            continue
        scores = df[sj].dropna().astype(float)
        if len(scores) < 10:
            continue
        full = config.FULL_SCORES.get(sj, 100)
        diff = scores.mean() / full
        sorted_s = scores.sort_values()
        hn = max(1, int(len(scores) * 0.27))  # 使用实际有效成绩数，避免 NaN 干扰
        hg = sorted_s.tail(hn).mean()
        lg = sorted_s.head(hn).mean()
        disc = (hg - lg) / full
        results.append({
            "科目": sj, "平均分": round(scores.mean(), 1),
            "难度系数": round(diff, 2),
            "难度评价": ("较易" if diff >= 0.8 else "适中" if diff >= 0.6 else "较难" if diff >= 0.4 else "很难"),
            "区分度": round(disc, 2),
            "区分度评价": ("优秀" if disc >= 0.4 else "良好" if disc >= 0.3 else "合格" if disc >= 0.2 else "需改进"),
            "建议": ("适当降低难度" if diff < 0.5 else "保持难度" if 0.5 <= diff <= 0.8 else "可适当增加难度"),
        })
    return pd.DataFrame(results)

def class_contribution_analysis(exam_id):
    """
    各班级学科贡献率分析
    v5.0优化：消除 N+1 查询，一次 SQL 查出全部数据再分组
    """
    try:
        conn = sqlite3.connect(config.DB_PATH)
        all_df = pd.read_sql_query(
            "SELECT student_id, student_name, class, subject, score "
            "FROM scores WHERE exam_id = ? AND class != ''",
            conn, params=(exam_id,)
        )
        conn.close()
        if all_df.empty:
            return pd.DataFrame()

        wide = all_df.pivot_table(
            index=["student_id", "student_name", "class"],
            columns="subject", values="score", aggfunc="first"
        ).reset_index()

        subs = [c for c in wide.columns if c not in ["student_id", "student_name", "class"]]
        if not subs:
            return pd.DataFrame()

        gavg = {s: wide[s].mean() for s in subs if s in wide.columns}

        rows = []
        for cls, cdf in wide.groupby("class"):
            if cdf.empty:
                continue
            row = {"班级": cls, "学生人数": len(cdf)}
            tot = 0.0
            for s in subs:
                if s in cdf.columns:
                    cm = cdf[s].astype(float).mean()
                    diff = round(cm - gavg.get(s, 0), 1)
                    row[f"{s}_均分差"] = diff
                    row[f"{s}_贡献"] = "+" if diff > 0 else "-"
                    tot += diff
            row["总贡献值"] = round(tot, 1)
            row["总体评价"] = "正向贡献" if tot > 0 else "负向拖累" if tot < 0 else "持平"
            rows.append(row)

        result = pd.DataFrame(rows)
        if not result.empty:
            result = result.sort_values("总贡献值", ascending=False).reset_index(drop=True)
        return result
    except Exception:
        logger.warning("class_contribution_analysis 失败: exam_id=%s", exam_id, exc_info=True)
        return pd.DataFrame()


def class_rank_change(exam_ids):
    """比较最近两次考试各班级的排名变化"""
    if len(exam_ids) < 2:
        return pd.DataFrame()
    try:
        recent = sorted(exam_ids)[-2:]
        prev = class_comparison(recent[0])
        curr = class_comparison(recent[1])
        if prev.empty or curr.empty:
            return pd.DataFrame()
        pr = prev[["班级", "年级排名"]].copy()
        pr.columns = ["班级", "上次排名"]
        cr = curr[["班级", "年级排名", "总分均分"]].copy()
        cr.columns = ["班级", "本次排名", "本次均分"]
        mg = pd.merge(pr, cr, on="班级", how="outer")
        mg["排名变化"] = mg["上次排名"] - mg["本次排名"]
        mg["变化标注"] = mg["排名变化"].apply(
            lambda x: f"↑{x}" if x > 0 else (f"↓{abs(x)}" if x < 0 else "→")
        )
        return mg.sort_values("本次排名").reset_index(drop=True)
    except Exception:
        logger.warning("class_rank_change 失败", exc_info=True)
        return pd.DataFrame()


def grade_overview(exam_id, class_filter=None):
    """年级整体概览 — 包装 class_overview"""
    from modules.data_loader import get_scores_by_exam
    df = get_scores_by_exam(exam_id, class_filter)
    if df.empty:
        return pd.DataFrame()
    subs = [c for c in df.columns if c not in ["student_id", "student_name", "class"]]
    return class_overview(df, subs, config.FULL_SCORES)


def class_comparison(exam_id):
    """
    班级横向对比 — 各班级的各科均分对比
    v5.0优化：消除 N+1 查询，一次 SQL 查出全部数据再分组
    """
    try:
        conn = sqlite3.connect(config.DB_PATH)
        all_df = pd.read_sql_query(
            "SELECT student_id, student_name, class, subject, score "
            "FROM scores WHERE exam_id = ? AND class != ''",
            conn, params=(exam_id,)
        )
        conn.close()
        if all_df.empty:
            return pd.DataFrame()

        wide = all_df.pivot_table(
            index=["student_id", "student_name", "class"],
            columns="subject", values="score", aggfunc="first"
        ).reset_index()

        subs = [c for c in wide.columns if c not in ["student_id", "student_name", "class"]]
        valid = [s for s in subs if s in wide.columns]

        rows = []
        for cls, cdf in wide.groupby("class"):
            if cdf.empty:
                continue
            row = {"班级": cls, "学生人数": len(cdf)}
            for s in valid:
                row[f"{s}均分"] = round(cdf[s].astype(float).mean(), 1)
            ct = cdf[valid].sum(axis=1)
            row["总分均分"] = round(ct.mean(), 1)
            row["总分最高"] = int(ct.max())
            row["总分最低"] = int(ct.min())
            tf = sum(config.FULL_SCORES.get(s, 100) for s in valid)
            row["得分率(%)"] = round(ct.mean() / tf * 100, 1)
            rows.append(row)

        result = pd.DataFrame(rows)
        if not result.empty:
            result = result.sort_values("总分均分", ascending=False).reset_index(drop=True)
            result["年级排名"] = range(1, len(result) + 1)
        return result
    except Exception:
        logger.warning("class_comparison 失败: exam_id=%s", exam_id, exc_info=True)
        return pd.DataFrame()

def class_ranking_in_grade(exam_id):
    """年级排名 — 全年级所有学生的总分排名"""
    from modules.data_loader import get_scores_by_exam
    df = get_scores_by_exam(exam_id, class_filter=None)
    if df.empty:
        return pd.DataFrame()
    subs = [c for c in df.columns if c not in ["student_id", "student_name", "class"]]
    return student_ranking(df, subs, rank_col="年级排名")


def get_class_avg_total(exam_id):
    """获取各班级总分均分"""
    comparison = class_comparison(exam_id)
    if comparison.empty:
        return {}
    return dict(zip(comparison["班级"], comparison["总分均分"]))


def class_trend_compare(exam_ids):
    """
    各班总分均分趋势对比
    v5.0优化：消除 N+1 查询，一次 SQL 批量查询
    """
    if not exam_ids:
        return pd.DataFrame()
    try:
        conn = sqlite3.connect(config.DB_PATH)
        exam_info = _exam_info(conn, exam_ids)
        if not exam_info:
            conn.close()
            return pd.DataFrame()

        placeholders = ",".join(["?"] * len(exam_ids))
        scores_df = pd.read_sql_query(
            "SELECT exam_id, student_id, class, subject, score "
            "FROM scores WHERE exam_id IN ({}) AND class != ''".format(placeholders),
            conn, params=list(exam_ids)
        )
        conn.close()

        if scores_df.empty:
            return pd.DataFrame()

        rows = []
        for eid, grp in scores_df.groupby("exam_id"):
            if eid not in exam_info:
                continue
            info = exam_info[eid]
            stu_total = grp.groupby(["class", "student_id"])["score"].sum().reset_index()
            avg_by_class = stu_total.groupby("class")["score"].mean().reset_index()
            for _, r in avg_by_class.iterrows():
                rows.append({
                    "考试": info["exam_name"], "日期": info["exam_date"],
                    "班级": r["class"], "总分均分": round(r["score"], 1)
                })
        return pd.DataFrame(rows)
    except Exception:
        logger.warning("class_trend_compare 失败", exc_info=True)
        return pd.DataFrame()


def get_top_bottom_distribution(exam_id):
    """年级前/后20%学生在各班的分布"""
    from modules.data_loader import get_scores_by_exam
    df = get_scores_by_exam(exam_id)
    if df.empty:
        return pd.DataFrame()
    subs = [c for c in df.columns if c not in ["student_id", "student_name", "class"]]
    df["总分"] = df[subs].sum(axis=1)
    df = df.sort_values("总分", ascending=False).reset_index(drop=True)
    n = len(df)
    top_n = max(1, int(n * 0.2))
    bot_n = max(1, int(n * 0.2))
    top20 = df.head(top_n)
    bot20 = df.tail(bot_n)
    rows = []
    for cls in df["class"].unique():
        if not cls or cls == "":
            continue
        total = len(df[df["class"] == cls])
        top_c = len(top20[top20["class"] == cls])
        bot_c = len(bot20[bot20["class"] == cls])
        rows.append({
            "班级": cls, "班级人数": total,
            "年级前20%人数": top_c, "年级后20%人数": bot_c,
            "前20%占比(%)": round(top_c / max(1, total) * 100, 1),
            "后20%占比(%)": round(bot_c / max(1, total) * 100, 1),
        })
    result = pd.DataFrame(rows)
    if not result.empty:
        result = result.sort_values("前20%占比(%)", ascending=False).reset_index(drop=True)
    return result


def compute_composite_score(exam_id, class_filter=None):
    """计算综合学情评分（0-100分）"""
    from modules.data_loader import get_scores_by_exam
    df = get_scores_by_exam(exam_id, class_filter)
    if df.empty:
        return 0, {}
    subs = [c for c in df.columns if c not in ["student_id", "student_name", "class"]]
    overview = class_overview(df, subs, config.FULL_SCORES)
    trow = overview[overview["科目"] == "总分"]
    if trow.empty:
        return 0, {}
    t = trow.iloc[0]
    tf = int(t["满分"])
    avg = float(t["平均分"])
    pr = float(t["及格率(%)"])
    er = float(t["优秀率(%)"])
    sd = float(t["标准差"])
    sr = avg / tf * 100
    srs = min(sr / 90 * 40, 40)
    ps = min(pr / 100 * 25, 25)
    es = min(er / 50 * 20, 20)
    sr_ratio = sd / (tf / len(subs)) if tf > 0 else 0
    ss = max(0, 15 - sr_ratio * 3)
    total = round(srs + ps + es + ss, 1)
    details = {
        "得分率得分": round(srs, 1), "及格率得分": round(ps, 1),
        "优秀率得分": round(es, 1), "标准差调节分": round(ss, 1),
        "得分率": round(sr, 1), "及格率(%)": pr,
        "优秀率(%)": er, "标准差": round(sd, 1),
    }
    return total, details


# ==================== 别名函数（保持向后兼容）=====================

score_correlation_matrix = correlation_matrix
subject_difficulty_analysis = difficulty_analysis
compute_comprehensive_score = compute_composite_score

