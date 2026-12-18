"""T13-T16 / T38-T41 · 语音流水线与语料。"""

import json
import sys
from pathlib import Path

import pytest

SAMPLE_DIR = Path(__file__).resolve().parent / "samples" / "meeting-inbox" / "M202610-OPS-01"


def _touch(path: Path, data: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


# ── T13 投递目录监听 ────────────────────────────────────────────────
def test_filename_identifier_check() -> None:
    from ops_metric_recalc.ingest.inbox import filename_has_identifier
    assert filename_has_identifier("recording_住院号12345678.wav")
    assert filename_has_identifier("患者张三_110101199001011234.m4a")
    assert not filename_has_identifier("recording.wav")


def test_inspect_meeting_flags_identifier(tmp_path: Path) -> None:
    from ops_metric_recalc.ingest.inbox import inspect_meeting_dir
    d = tmp_path / "M1"
    _touch(d / "recording.wav")
    _touch(d / "患者李四_12345678.wav")
    entry = inspect_meeting_dir(d)
    assert entry.status == "失败" and entry.flagged_identifier


def test_inspect_meeting_reports_missing_files(tmp_path: Path) -> None:
    from ops_metric_recalc.ingest.inbox import inspect_meeting_dir
    d = tmp_path / "M2"
    _touch(d / "recording.wav")
    entry = inspect_meeting_dir(d)
    assert entry.status == "失败" and "缺" in entry.reject_reason


def test_batch_one_failure_does_not_stop_others(tmp_path: Path) -> None:
    from ops_metric_recalc.ingest.inbox import process_batch
    for mid in ("M-OK1", "M-BAD", "M-OK2"):
        _touch(tmp_path / mid / "recording.wav")
        _touch(tmp_path / mid / "indicator-aliases.xlsx")
        _touch(tmp_path / mid / "indicator-values.xlsx")
    _touch(tmp_path / "M-BAD" / "患者_12345678.wav")  # 这场会被拒收
    calls = []
    def process_one(entry):
        calls.append(entry.meeting_id)
        return "done"
    result = process_batch(tmp_path, process_one)
    assert len(result["ok"]) == 2 and len(result["failed"]) == 1
    assert set(calls) == {"M-OK1", "M-OK2"}


# ── T14 ffmpeg 解码策略 ─────────────────────────────────────────────
def test_decode_with_policy_on_sample() -> None:
    from ops_metric_recalc.ingest.audio_decoder import decode_with_policy
    outcome = decode_with_policy(SAMPLE_DIR / "recording.wav")
    assert outcome.audio.sample_rate == 16000
    assert isinstance(outcome.warnings, tuple)


def test_doctor_decoder() -> None:
    from ops_metric_recalc.ingest.audio_decoder import doctor_decoder
    report = doctor_decoder()
    assert "ffmpeg" in report and "pcm_wav" in report


# ── T15 ASR 权重 doctor ─────────────────────────────────────────────
def test_check_weights_complete(tmp_path: Path) -> None:
    from ops_metric_recalc.asr.doctor import check_weights, doctor_exit_code
    for comp in ("paraformer-zh", "fsmn-vad", "ct-punc", "cam++"):
        _touch(tmp_path / comp / "model.bin")
    report = check_weights(tmp_path)
    assert report["complete"] and doctor_exit_code(tmp_path) == 0


def test_check_weights_missing_reports_component(tmp_path: Path) -> None:
    from ops_metric_recalc.asr.doctor import check_weights, doctor_exit_code
    _touch(tmp_path / "paraformer-zh" / "m.bin")
    report = check_weights(tmp_path)
    assert not report["complete"] and doctor_exit_code(tmp_path) != 0
    names = {m["name"] for m in report["missing"]}
    assert "cam++" in names and "fsmn-vad" in names


# ── T16 热词 AB ─────────────────────────────────────────────────────
def test_hotword_params_two_forms() -> None:
    from ops_metric_recalc.asr.hotword import build_hotword_params
    params = build_hotword_params(["床位使用率", "医保占比", "床位使用率"])
    assert params["hotword"] == "床位使用率 医保占比"
    assert params["hotwords"] == ["床位使用率", "医保占比"]


def test_hotword_ab_compares_term_wer_only(tmp_path: Path) -> None:
    from ops_metric_recalc.asr.hotword import (
        TermErrorCount, compare_ab, write_ab_report,
    )
    base = TermErrorCount(20, 100, 30, 100)
    hot = TermErrorCount(8, 100, 29, 100)
    result = compare_ab(base, hot)
    assert result["term_delta"] == pytest.approx(0.12)
    assert result["baseline_term_wer"] == 0.2 and result["hotword_term_wer"] == 0.08
    path = write_ab_report(result, tmp_path, sample_count=100)
    assert "术语错误率" in path.read_text(encoding="utf-8")


# ── T38 公开语料脚本 ────────────────────────────────────────────────
def test_fetch_script_offline_and_check(monkeypatch, tmp_path: Path) -> None:
    script = Path(__file__).resolve().parents[1] / "scripts" / "fetch_public_corpora.py"
    monkeypatch.syspath_prepend(str(script.parent))
    import importlib.util
    spec = importlib.util.spec_from_file_location("fetch_public_corpora", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "CORPORA_DIR", tmp_path / "corpora")
    monkeypatch.setattr(mod, "MANIFEST", tmp_path / "corpora" / "manifest.json")
    monkeypatch.setattr(mod, "STRESS_DIR", tmp_path)
    rc = mod.main(["--offline"])
    assert rc == 3  # 降级退出码非 0
    assert mod.check() == 0
    manifest = json.loads((tmp_path / "corpora" / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["entries"]) >= 22


# ── T39 说话人分离 ──────────────────────────────────────────────────
def test_merge_same_speaker_concat_text() -> None:
    from ops_metric_recalc.asr.speaker import merge_same_speaker
    from ops_metric_recalc.transcript import TranscriptSegment
    segs = [
        TranscriptSegment(0, 1000, "本月", "spk0"),
        TranscriptSegment(1200, 2000, "床位使用率", "spk0"),
        TranscriptSegment(3000, 4000, "系统值", "spk1"),
    ]
    merged = merge_same_speaker(segs)
    assert len(merged) == 2 and merged[0].text == "本月床位使用率"


def test_speaker_reliability_over_count() -> None:
    from ops_metric_recalc.asr.speaker import attribution_inputs, judge_reliability
    from ops_metric_recalc.transcript import TranscriptSegment
    segs = [TranscriptSegment(0, 1000, "x", "spk0"), TranscriptSegment(1000, 2000, "y", "spk1")]
    verdict = judge_reliability(segs, attendee_count=1)
    assert not verdict.reliable and "超出" in verdict.reason
    assert "speaker" not in attribution_inputs(segs[0])  # 归因输入剥离 speaker


# ── T40 片段单调性 ──────────────────────────────────────────────────
def test_monotonic_rejects_out_of_order() -> None:
    from ops_metric_recalc.asr.segments import check_monotonic, quote_recoverable
    from ops_metric_recalc.transcript import TranscriptSegment
    segs = [
        TranscriptSegment(0, 1000, "第一句"),
        TranscriptSegment(500, 1500, "乱序句"),  # 起点 500 < 前终点 1000
        TranscriptSegment(2000, 3000, "第三句"),
    ]
    result = check_monotonic(segs)
    assert len(result.kept) == 2 and result.unanchored_count == 1
    assert quote_recoverable(segs[0], "一句")


def test_save_transcript(tmp_path: Path) -> None:
    from ops_metric_recalc.asr.segments import save_transcript
    from ops_metric_recalc.transcript import TranscriptSegment
    path = save_transcript([TranscriptSegment(0, 1000, "本月指标")], tmp_path, "M1")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["segments"][0]["text"] == "本月指标"


# ── T41 流式双通道 ──────────────────────────────────────────────────
def test_streaming_final_is_superset() -> None:
    from ops_metric_recalc.asr.streaming import (
        StreamState, feed_chunk, replace_with_final,
    )
    from ops_metric_recalc.transcript import TranscriptSegment
    state = StreamState()
    feed_chunk(state, TranscriptSegment(0, 1000, "粗稿1"))
    feed_chunk(state, TranscriptSegment(1000, 2000, "粗稿2"))
    final = [TranscriptSegment(0, 1000, "终稿1"), TranscriptSegment(1000, 2000, "终稿2"),
             TranscriptSegment(2000, 3000, "终稿3")]
    assert replace_with_final(state, final) is True
    assert len(state.active) == 3
    assert all("final" in s.origin for s in state.final)


def test_streaming_rejects_shrinking_final() -> None:
    from ops_metric_recalc.asr.streaming import StreamState, feed_chunk, replace_with_final
    from ops_metric_recalc.transcript import TranscriptSegment
    state = StreamState()
    feed_chunk(state, TranscriptSegment(0, 1000, "粗稿1"))
    feed_chunk(state, TranscriptSegment(1000, 2000, "粗稿2"))
    # 终稿只剩 1 条，少于粗稿 2 条 -> 视为回归，拒绝替换
    assert replace_with_final(state, [TranscriptSegment(0, 500, "少了一句")]) is False
    assert state.final == []  # 拒绝后不污染已有状态
