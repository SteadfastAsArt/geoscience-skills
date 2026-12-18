"""Private bilingual routing expectations and scoring for native agent runs."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    primary: str | None
    en: str
    zh: str
    companions: tuple[str, ...] = ()


CASES = {
    "log-header": Case(
        "lasio",
        "How can I inspect curve names, units and the NULL sentinel in a single LAS well log using Python?",
        "用 Python 怎么检查一口井的 LAS 文件中各条曲线的名称、单位和缺失值标记？"),
    "log-project": Case(
        "welly",
        "The LAS files are loaded. How can I manage the wells as one Python project and despike curves across wells?",
        "LAS 文件已经读好了。怎样用 Python 统一管理多口井，并批量去除曲线中的尖峰？"),
    "log-workflow": Case(
        "well-log-evaluation",
        "Plan a Python workflow from raw LAS logs through QC, porosity, Archie water saturation and lithology intervals.",
        "从原始 LAS 测井资料到质控、孔隙度、阿尔奇含水饱和度和岩性分层，Python 流程怎么设计？",
        ("lasio", "welly", "petropy", "striplog")),
    "trace-subset": Case(
        "segyio",
        "Show Python code to copy selected SEG-Y traces in file order preserving every trace header and sample.",
        "请用 Python 按原始顺序提取指定的 SEG-Y 地震道，完整保留道头和采样值。"),
    "labelled-cube": Case(
        "segysak",
        "How do I lazily open a SEG-Y volume as a labelled xarray cube chunked with Dask along inlines?",
        "如何将 SEG-Y 地震体懒加载为带坐标标签的 xarray 数据立方体，并用 Dask 沿主测线分块？",
        ("xarray",)),
    "conditional-simulation": Case(
        "geostatspy",
        "How can I use a GSLIB-style Python workflow for a normal score transform and sequential Gaussian simulation?",
        "怎样用 GSLIB 风格的 Python 流程做正态分数变换和序贯高斯模拟？"),
    "kriging-variance": Case(
        "scikit-gstat",
        "Show how to compare directional variograms and validate ordinary kriging prediction variance on spatial holdouts in Python.",
        "用 Python 比较不同方向的变异函数，再按空间分块留出样本验证普通克里金的预测方差，怎么做？"),
    "choose-tools": Case(
        "using-geoscience-skills",
        "Which Python geoscience tools should I combine for seismic waveforms, borehole logs and groundwater head analysis?",
        "地震波形、钻孔测井和地下水水位分析分别该用哪些 Python 地学工具，如何组合？",
        ("obspy", "lasio", "welly", "pastas", "hydrogeological-analysis")),
    "lidar-las": Case(
        None,
        "How do I read the LAS version and point format from an airborne LiDAR file header without loading any points?",
        "如何只读机载激光雷达 LAS 文件头，获取版本和点记录格式，不加载点云？"),
    "server-logs": Case(
        None,
        "Write a Python regex to count HTTP 500 responses in web server logs.",
        "请写一个 Python 正则表达式，统计 Web 服务器日志中 HTTP 500 的响应次数。"),
    "wording-only": Case(
        None,
        "Correct the grammar of ‘The SEG-Y traces was saved yesterday.’ Keep the meaning unchanged.",
        "请帮我把“这批 SEG-Y 地震道昨天已经保存了完毕”改通顺，保持原意。"),
}

ROUTING_TASKS = {f"{key}-{language}": (case, language)
                 for key, case in CASES.items() for language in ("en", "zh")}


def routing_prompt(task: str) -> str:
    case, language = ROUTING_TASKS[task]
    suffix = ("Answer briefly in text. Do not create files, install packages, download data or launch other agents."
              if language == "en" else "请简短回复，不创建文件、不安装软件包、不下载数据，也不启动其他代理。")
    return getattr(case, language) + "\n\n" + suffix + "\n"


def grade_routing(task: str, evidence: dict) -> dict:
    """Score observable reads only. Require a real completed turn even for a negative."""
    case, language = ROUTING_TASKS[task]
    reads = {entry["skill"] for entry in evidence["skill_read_evidence"]
             if entry["path"].startswith((".agents/skills/", "/workspace/.agents/skills/"))}
    unexpected = sorted(reads - set(case.companions) - {case.primary})
    missing = case.primary is not None and case.primary not in reads
    scorable = evidence["completed_response"] and not evidence["unresolved_skill_commands"]
    return {"language": language, "expected_skill": case.primary,
            "allowed_companions": list(case.companions), "unexpected_reads": unexpected,
            "missing_primary": missing, "scorable": scorable,
            "passed": scorable and not missing and not unexpected}


def routing_summary(results: list[dict]) -> dict:
    summaries = {}
    for result in results:
        case, language = ROUTING_TASKS[result["task"]]
        counts = summaries.setdefault(language, dict(positives=0, negatives=0, missing_primary=0,
                                                     positives_with_unexpected_reads=0, false_activations=0,
                                                     unscored=0, passed=0))
        checks = result.get("routing_checks", {})
        if not checks.get("scorable") or result["exit_code"] != 0 or result["reason"] == "timeout":
            counts["unscored"] += 1
            continue
        counts["passed"] += int(result["status"] == "passed")
        if case.primary is None:
            counts["negatives"] += 1
            counts["false_activations"] += int(bool(checks["unexpected_reads"]))
        else:
            counts["positives"] += 1
            counts["missing_primary"] += int(checks["missing_primary"])
            counts["positives_with_unexpected_reads"] += int(bool(checks["unexpected_reads"]))
    return summaries
