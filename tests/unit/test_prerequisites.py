from localdeck.prerequisites import check_prerequisites


def test_reports_missing_ffmpeg():
    status = check_prerequisites(lambda name: "/ok" if name != "ffmpeg" else None)
    assert status.ffmpeg is False
    assert status.chrome is True
