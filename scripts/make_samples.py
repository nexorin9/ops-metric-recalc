#!/usr/bin/env python3
"""生成一场真实形态的样例经营分析会（可重跑，产物一致）。

产出（tests/samples/meeting-inbox/<MEETING_ID>/）：
  recording.wav            会议机形态录音：44.1kHz 双声道 + 前 10 秒静音 + 真实语音
  indicator-aliases.xlsx   运营部维护的指标别名词表
  indicator-values-2026-10.xlsx  运营部导出的月度指标表（多表头 / 合并单元格 / 千分位 / 万元 / 生僻字 / 合计行）
  indicator-values-2026-10-gbk.csv 同一张表的 GB18030 投递版本
  attendees.xlsx           参会名单（说话人 → 科室 / 角色，仅参考列）
  agenda.xlsx              议程（议题与时间窗）
  recording.transcript.json 会议系统转写导出稿（带时间戳，交给产品做锚点交叉校验）

录音用本机 TTS 合成真实中文语音（无 `say` 时退到确定性的带限噪声占位），
再重采样到 44.1kHz、升为双声道、加首部静音——不是"看起来像"的假数据。
"""

from __future__ import annotations

import csv
import io
import json
import math
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_ROOT = PROJECT_ROOT / "tests" / "samples" / "meeting-inbox"
MEETING_ID = "M202610-OPS-01"
TARGET_RATE = 44100
LEAD_SILENCE_MS = 10000
GAP_MS = 900

# 会上实际说的话：谁说的、说了什么、属于哪个指标
UTTERANCES = [
    ("spk0", "本月床位使用率是 78.5%"),
    ("spk1", "本月平均住院日 7.2 天"),
    ("spk0", "本月医保收入占比 41.0%"),
    ("spk2", "本月次均费用 1280 元"),
]

ALIAS_ROWS = [
    ("床位使用率", "BED_OCC", "床位使用率", "HOSP", "%"),
    ("平均住院日", "ALOS", "平均住院日", "STD", "天"),
    ("医保收入占比", "INSURANCE_RATIO", "医保收入占比", "STD", "%"),
    ("次均费用", "COST_PER_VISIT", "次均费用", "STD", "元"),
    ("医保占比", "INSURANCE_RATIO", "医保收入占比", "STD", "%"),
    ("平均住院天数", "ALOS", "平均住院日", "STD", "天"),
]

ATTENDEES = [
    (0, "运营部", "统计员"),
    (1, "财务科", "成本会计"),
    (2, "运营部", "主管"),
]

AGENDA = [
    ("床位使用率与床位供给", 0, 10000),
    ("平均住院日与床位周转", 10000, 20000),
    ("医保收入结构", 20000, 30000),
    ("次均费用与控费", 30000, 40000),
]

# 指标编码 / 名称 / 数值 / 单位 / 口径编码 / 口径版本 / 科室 / 成分快照
INDICATOR_ROWS = [
    ("BED_OCC", "床位使用率", "82.3", "%", "ALL", 2, "临床科室", {"used_bed_days_hosp": "785", "used_bed_days_all": "823", "bed_days": "1,000"}),
    ("ALOS", "平均住院日", "7.2", "天", "STD", 1, "临床科室", {"inpatient_days": "5,760", "discharges": "800"}),
    ("INSURANCE_RATIO", "医保收入占比", "38.5", "%", "STD", 1, "运营部", {"insurance_revenue": "4,100", "total_revenue": "10,000"}),
    ("COST_PER_VISIT", "次均费用", "1,280", "元", "STD", 1, "运营部", {"visits": "200"}),
    ("TOTAL_REVENUE", "业务收入", "10,000", "万元", "STD", 1, "㐀城院区", {}),
]

COMPONENT_COLUMNS = [
    "成分_住院占用床日",
    "成分_全院占用床日",
    "成分_实有床日",
    "成分_住院人天",
    "成分_出院人次",
    "成分_医保收入",
    "成分_总收入",
    "成分_总费用",
    "成分_门急诊人次",
]
COMPONENT_KEYS = {
    "成分_住院占用床日": "used_bed_days_hosp",
    "成分_全院占用床日": "used_bed_days_all",
    "成分_实有床日": "bed_days",
    "成分_住院人天": "inpatient_days",
    "成分_出院人次": "discharges",
    "成分_医保收入": "insurance_revenue",
    "成分_总收入": "total_revenue",
    "成分_总费用": "total_cost",
    "成分_门急诊人次": "visits",
}


def tts_voice() -> str:
    """挑一个可用的中文语音；没有就用系统默认。"""
    if not shutil.which("say"):
        return ""
    try:
        listing = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    for line in listing.splitlines():
        if "zh_CN" in line:
            name = line.split("(")[0].strip()
            if name:
                return name
    return ""


def synth_tts(text: str, voice: str) -> tuple[list[int], int]:
    """用本机 TTS 合成真实语音，返回 (16k 单声道样本, 采样率)。"""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "utterance.wav"
        cmd = ["say", "-o", str(path), "--data-format=LEI16@16000"]
        if voice:
            cmd[1:1] = ["-v", voice]
        cmd.append(text)
        subprocess.run(cmd, check=True, capture_output=True, timeout=120)
        with wave.open(str(path), "rb") as wf:
            rate = wf.getframerate()
            channels = wf.getnchannels()
            raw = wf.readframes(wf.getnframes())
    samples = list(struct.unpack("<%dh" % (len(raw) // 2), raw))
    if channels == 2:
        samples = [(samples[i] + samples[i + 1]) // 2 for i in range(0, len(samples) - 1, 2)]
    return samples, rate


def synth_placeholder(text: str) -> tuple[list[int], int]:
    """无 TTS 时的确定性占位：按字数生成带限噪声脉冲（无语音语义，仅保时间轴）。"""
    rate = 16000
    duration = max(1.0, len(text) * 0.18)
    count = int(rate * duration)
    samples: list[int] = []
    seed = sum(ord(c) for c in text)
    for i in range(count):
        value = math.sin(i / 12.0) * math.sin(i / (37.0 + seed % 11))
        envelope = math.sin(math.pi * (i % 4000) / 4000) ** 2
        samples.append(int(value * envelope * 6000))
    return samples, rate


def resample(samples: list[int], src_rate: int, dst_rate: int) -> list[int]:
    if src_rate == dst_rate:
        return samples
    try:
        import audioop  # type: ignore

        raw = struct.pack("<%dh" % len(samples), *samples)
        converted, _ = audioop.ratecv(raw, 2, 1, src_rate, dst_rate, None)
        return list(struct.unpack("<%dh" % (len(converted) // 2), converted))
    except Exception:
        out_len = max(1, int(len(samples) * dst_rate / src_rate))
        ratio = src_rate / dst_rate
        out: list[int] = []
        for i in range(out_len):
            pos = i * ratio
            i0 = int(pos)
            frac = pos - i0
            i1 = min(i0 + 1, len(samples) - 1)
            out.append(int(samples[i0] * (1 - frac) + samples[i1] * frac))
        return out


def build_recording(voice: str) -> tuple[list[int], list[tuple[int, int, str, str]], str]:
    """拼出会场录音：10 秒静音 + 四句话（句间留 900ms 间隔），返回 (44.1k 样本, 片段边界, 合成方式)。"""
    track: list[int] = [0] * int(TARGET_RATE * LEAD_SILENCE_MS / 1000)
    bounds: list[tuple[int, int, str, str]] = []
    synth = synth_tts if voice else synth_placeholder
    mode = "本机 TTS 合成（真实中文语音）" if voice else "确定性带限噪声占位（本机无 TTS）"
    for speaker, text in UTTERANCES:
        samples, rate = synth(text, voice)
        resampled = resample(samples, rate, TARGET_RATE)
        start = len(track)
        track.extend(resampled)
        bounds.append((start, len(track), speaker, text))
        track.extend([0] * int(TARGET_RATE * GAP_MS / 1000))
    return track, bounds, mode


def write_wav(path: Path, mono: list[int]) -> None:
    """写成 44.1kHz 双声道（会议室录音机常见形态）。"""
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(TARGET_RATE)
        frames = bytearray()
        for value in mono:
            frames += struct.pack("<hh", value, value)
        wf.writeframes(bytes(frames))


def write_alias_table(path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "指标别名词表"
    sheet.append(["运营部 指标别名词表"])
    sheet.append(["维护：运营部统计员　　版本：2026-10"])
    sheet.append(["别名", "指标编码", "指标名称", "默认口径编码", "单位"])
    for row in ALIAS_ROWS:
        sheet.append(list(row))
    sheet.merge_cells("A1:E1")
    sheet.merge_cells("A2:E2")
    sheet["A1"].font = Font(bold=True, size=14)
    sheet["A3"].font = Font(bold=True)
    for column, width in zip("ABCDE", (22, 20, 20, 16, 8)):
        sheet.column_dimensions[column].width = width
    workbook.save(path)


def write_indicator_table(path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "运营月度指标"
    sheet.append(["XX市第一人民医院 运营月度指标导出表"])
    sheet.append(["统计期间：2026-10　　单位：见行内单位列　　导出人：运营部统计员"])
    header = ["科室", "指标编码", "指标名称", "数值", "单位", "口径编码", "口径版本", "期间"] + COMPONENT_COLUMNS
    sheet.append(header)
    for code, name, value, unit, caliber, version, dept, components in INDICATOR_ROWS:
        row = [dept, code, name, value, unit, caliber, version, "2026-10"]
        for column in COMPONENT_COLUMNS:
            row.append(components.get(COMPONENT_KEYS[column], ""))
        sheet.append(row)
    sheet.append([])  # 空行
    sheet.append(["合计", "", "本月合计", "", "", "", "", "2026-10"] + [""] * len(COMPONENT_COLUMNS))
    sheet.merge_cells("A1:H1")
    sheet.merge_cells("A2:H2")
    sheet.merge_cells("A4:A5")  # 科室列合并
    for cell in ("A1", "A2"):
        sheet[cell].font = Font(bold=True, size=13)
    for cell in sheet[3]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    sheet.column_dimensions["A"].width = 14
    for column in "BCDEFGH":
        sheet.column_dimensions[column].width = 14
    workbook.save(path)


def write_indicator_csv_gbk(path: Path) -> None:
    """同一张表的 GB18030 投递版本（老系统导出的常见编码）。"""
    header = ["科室", "指标编码", "指标名称", "数值", "单位", "口径编码", "口径版本", "期间"] + COMPONENT_COLUMNS
    lines = [header]
    for code, name, value, unit, caliber, version, dept, components in INDICATOR_ROWS:
        cells = [dept, code, name, value, unit, caliber, str(version), "2026-10"]
        cells += [components.get(COMPONENT_KEYS[column], "") for column in COMPONENT_COLUMNS]
        lines.append(cells)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerows(lines)
    path.write_bytes(buffer.getvalue().encode("gb18030"))


def write_attendees(path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "参会名单"
    sheet.append(["speaker_index", "dept", "role"])
    for index, dept, role in ATTENDEES:
        sheet.append([index, dept, role])
    workbook.save(path)


def write_agenda(path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "议程"
    sheet.append(["topic", "start_ms", "end_ms"])
    for topic, start, end in AGENDA:
        sheet.append([topic, start, end])
    workbook.save(path)


def write_transcript(path: Path, bounds: list[tuple[int, int, str, str]], mode: str) -> None:
    """写会议系统转写导出稿。

    第一条是落在录音首段静音里的幻听（2–4 秒处没有任何语音），
    用于验证锚点交叉校验会把它拒收——它按时间序排在最前，不是靠乱序被挡下的。
    """
    segments = [
        {
            "start": 2000,
            "end": 4000,
            "text": "床位使用率 99%",
            "speaker": "spk0",
            "timestamp": [2000],
        }
    ]
    for start, end, speaker, text in bounds:
        segments.append(
            {
                "start": int(start * 1000 / TARGET_RATE),
                "end": int(end * 1000 / TARGET_RATE),
                "text": text,
                "speaker": speaker,
                "timestamp": [int(start * 1000 / TARGET_RATE)],
            }
        )
    payload = {
        "source": f"会议系统转写导出（{mode}）",
        "meeting_id": MEETING_ID,
        "segments": segments,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    meeting_dir = SAMPLE_ROOT / MEETING_ID
    meeting_dir.mkdir(parents=True, exist_ok=True)
    voice = tts_voice()
    track, bounds, mode = build_recording(voice)
    write_wav(meeting_dir / "recording.wav", track)
    write_alias_table(meeting_dir / "indicator-aliases.xlsx")
    write_indicator_table(meeting_dir / "indicator-values-2026-10.xlsx")
    write_indicator_csv_gbk(meeting_dir / "indicator-values-2026-10-gbk.csv")
    write_attendees(meeting_dir / "attendees.xlsx")
    write_agenda(meeting_dir / "agenda.xlsx")
    write_transcript(meeting_dir / "recording.transcript.json", bounds, mode)
    print(f"样例会已生成：{meeting_dir}")
    print(f"  合成方式：{mode}")
    print(f"  录音时长：{len(track) / TARGET_RATE:.1f}s（44.1kHz 双声道，前 {LEAD_SILENCE_MS // 1000}s 静音）")
    for start, end, speaker, text in bounds:
        print(f"  片段 {int(start * 1000 / TARGET_RATE):>6d}ms–{int(end * 1000 / TARGET_RATE):>6d}ms  {speaker}  {text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
