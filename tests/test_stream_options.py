"""Tests for conversion stream configuration panels."""

from unittest.mock import Mock

import pytest

from xenon.core.conversion import (
    AudioOptions,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)
from xenon.gui.components.stream_options import (
    AudioOptionsPanel,
    SubtitleOptionsPanel,
    VideoOptionsPanel,
)


@pytest.fixture(
    params=[
        VideoOptionsPanel,
        AudioOptionsPanel,
        SubtitleOptionsPanel,
    ],
    ids=["video", "audio", "subtitle"],
)
def panel(request, qt_app):
    widget = request.param()

    yield widget

    widget.close()
    widget.deleteLater()


@pytest.fixture
def video(qt_app):
    widget = VideoOptionsPanel()

    yield widget

    widget.close()
    widget.deleteLater()


@pytest.fixture
def audio(qt_app):
    widget = AudioOptionsPanel()

    yield widget

    widget.close()
    widget.deleteLater()


@pytest.fixture
def subtitle(qt_app):
    widget = SubtitleOptionsPanel()

    yield widget

    widget.close()
    widget.deleteLater()


def test_default_mode(panel):
    assert panel.mode == StreamMode.COPY


def test_default_encoder(panel):
    assert panel.encoder is None


def test_default_encoding_controls_disabled(panel):
    assert all(
        not control.isEnabled()
        for control in panel._encoding_controls
    )


def test_encode_mode(panel):
    panel.set_mode(StreamMode.ENCODE)

    assert panel.mode == StreamMode.ENCODE
    assert panel.encoder is not None

    assert panel._encoder_combo.isEnabled()


def test_discard_mode(panel):
    panel.set_mode(StreamMode.DISCARD)

    assert panel.mode == StreamMode.DISCARD
    assert panel.encoder is None

    assert all(
        not control.isEnabled()
        for control in panel._encoding_controls
    )


def test_mode_changed_signal(panel):
    callback = Mock()

    panel.options_changed.connect(callback)

    panel.set_mode(StreamMode.ENCODE)

    callback.assert_called_once_with()


def test_unknown_encoder_rejected(panel):
    with pytest.raises(ValueError):
        panel.set_encoder("unknown_encoder")


def test_encoder_selection_preserved(panel):
    panel.set_mode(StreamMode.ENCODE)

    encoder = panel.encoder

    panel.set_mode(StreamMode.COPY)
    panel.set_mode(StreamMode.ENCODE)

    assert panel.encoder == encoder


def test_video_default_options(video):
    assert video.options() == VideoOptions()


def test_video_encode_defaults(video):
    video.set_mode(StreamMode.ENCODE)

    assert video.options() == VideoOptions(
        mode=StreamMode.ENCODE,
        encoder="libx264",
    )


def test_video_bitrate_conversion(video):
    video.set_mode(StreamMode.ENCODE)

    video._bit_rate.setValue(2_500)

    assert video.options().bit_rate == 2_500_000


def test_video_quality(video):
    video.set_mode(StreamMode.ENCODE)

    video._quality.setValue(23)

    assert video.options().quality == 23


def test_video_zero_quality(video):
    video.set_mode(StreamMode.ENCODE)

    video._quality.setValue(0)

    assert video.options().quality == 0


def test_video_quality_disables_bitrate(video):
    video.set_mode(StreamMode.ENCODE)

    video._quality.setValue(23)

    assert not video._bit_rate.isEnabled()
    assert video.options().bit_rate is None


def test_video_bitrate_disables_quality(video):
    video.set_mode(StreamMode.ENCODE)

    video._bit_rate.setValue(2_500)

    assert not video._quality.isEnabled()
    assert video.options().quality is None


def test_video_automatic_quality_restores_bitrate(video):
    video.set_mode(StreamMode.ENCODE)

    video._quality.setValue(23)
    video._quality.setValue(-1)

    assert video._bit_rate.isEnabled()


def test_video_automatic_bitrate_restores_quality(video):
    video.set_mode(StreamMode.ENCODE)

    video._bit_rate.setValue(2_500)
    video._bit_rate.setValue(0)

    assert video._quality.isEnabled()


def test_video_preset(video):
    video.set_mode(StreamMode.ENCODE)

    video._preset_combo.setCurrentText("fast")

    assert video.options().preset == "fast"


def test_video_resolution(video):
    video.set_mode(StreamMode.ENCODE)

    video._width.setValue(1920)
    video._height.setValue(1080)

    options = video.options()

    assert options.width == 1920
    assert options.height == 1080


def test_video_automatic_height(video):
    video.set_mode(StreamMode.ENCODE)

    video._width.setValue(1280)

    options = video.options()

    assert options.width == 1280
    assert options.height is None


def test_video_frame_rate(video):
    video.set_mode(StreamMode.ENCODE)

    video._frame_rate.setValue(29.97)

    assert video.options().frame_rate == pytest.approx(
        29.97
    )


def test_video_unsupported_quality_disabled(video):
    video.set_mode(StreamMode.ENCODE)

    video.set_encoder("libvpx-vp9")

    assert not video._quality.isEnabled()
    assert not video._preset_combo.isEnabled()


def test_video_unsupported_quality_omitted(video):
    video.set_mode(StreamMode.ENCODE)

    video._quality.setValue(23)
    video._preset_combo.setCurrentText("fast")

    video.set_encoder("libvpx-vp9")

    options = video.options()

    assert options.quality is None
    assert options.preset is None


def test_video_copy_omits_encoding_options(video):
    video.set_mode(StreamMode.ENCODE)

    video._width.setValue(1920)
    video._quality.setValue(23)

    video.set_mode(StreamMode.COPY)

    assert video.options() == VideoOptions()


def test_video_discard_omits_encoding_options(video):
    video.set_mode(StreamMode.ENCODE)

    video._width.setValue(1920)

    video.set_mode(StreamMode.DISCARD)

    assert video.options() == VideoOptions(
        mode=StreamMode.DISCARD,
    )


def test_video_retains_configuration(video):
    video.set_mode(StreamMode.ENCODE)

    video._width.setValue(1920)

    video.set_mode(StreamMode.COPY)
    video.set_mode(StreamMode.ENCODE)

    assert video.options().width == 1920


def test_audio_default_options(audio):
    assert audio.options() == AudioOptions()


def test_audio_encode_defaults(audio):
    audio.set_mode(StreamMode.ENCODE)

    assert audio.options() == AudioOptions(
        mode=StreamMode.ENCODE,
        encoder="aac",
    )


def test_audio_bitrate_conversion(audio):
    audio.set_mode(StreamMode.ENCODE)

    audio._bit_rate.setValue(192)

    assert audio.options().bit_rate == 192_000


def test_audio_sample_rate(audio):
    audio.set_mode(StreamMode.ENCODE)

    audio._sample_rate.setValue(48_000)

    assert audio.options().sample_rate == 48_000


def test_audio_channels(audio):
    audio.set_mode(StreamMode.ENCODE)

    audio._channels.setValue(2)

    assert audio.options().channels == 2


def test_audio_copy_omits_encoding_options(audio):
    audio.set_mode(StreamMode.ENCODE)

    audio._bit_rate.setValue(192)
    audio._sample_rate.setValue(48_000)

    audio.set_mode(StreamMode.COPY)

    assert audio.options() == AudioOptions()


def test_audio_discard_omits_encoding_options(audio):
    audio.set_mode(StreamMode.ENCODE)

    audio._channels.setValue(2)

    audio.set_mode(StreamMode.DISCARD)

    assert audio.options() == AudioOptions(
        mode=StreamMode.DISCARD,
    )


def test_subtitle_default_options(subtitle):
    assert subtitle.options() == SubtitleOptions()


def test_subtitle_encode_options(subtitle):
    subtitle.set_mode(StreamMode.ENCODE)
    subtitle.set_encoder("mov_text")

    assert subtitle.options() == SubtitleOptions(
        mode=StreamMode.ENCODE,
        encoder="mov_text",
    )


def test_subtitle_discard_options(subtitle):
    subtitle.set_mode(StreamMode.DISCARD)

    assert subtitle.options() == SubtitleOptions(
        mode=StreamMode.DISCARD,
    )


def test_video_width_changed_signal(video):
    video.set_mode(StreamMode.ENCODE)

    callback = Mock()

    video.options_changed.connect(callback)

    video._width.setValue(1920)

    callback.assert_called_once_with()


def test_audio_sample_rate_changed_signal(audio):
    audio.set_mode(StreamMode.ENCODE)

    callback = Mock()

    audio.options_changed.connect(callback)

    audio._sample_rate.setValue(48_000)

    callback.assert_called_once_with()


def test_replace_encoders(panel):
    panel.set_encoders(("first", "second"))

    assert panel._encoder_combo.count() == 2

    assert panel._encoder_combo.itemText(0) == "first"
    assert panel._encoder_combo.itemText(1) == "second"


def test_preserve_available_encoder(panel):
    panel.set_encoders(("first", "second"))
    panel.set_encoder("second")

    panel.set_mode(StreamMode.ENCODE)

    panel.set_encoders(("second", "third"))

    assert panel.encoder == "second"


def test_removed_encoder_requires_selection(panel):
    panel.set_encoders(("first",))
    panel.set_encoder("first")
    panel.set_mode(StreamMode.ENCODE)

    panel.set_encoders(("second",))

    assert panel.encoder is None
    assert panel.mode == StreamMode.ENCODE

    assert panel._encoder_combo.isEnabled()


def test_empty_encoder_list(panel):
    panel.set_mode(StreamMode.ENCODE)
    panel.set_encoders(())

    assert panel.encoder is None

    assert all(
        not control.isEnabled()
        for control in panel._encoding_controls
    )


def test_replace_encoders_preserves_mode(panel):
    panel.set_mode(StreamMode.DISCARD)

    panel.set_encoders(("first",))

    assert panel.mode == StreamMode.DISCARD


def test_replace_encoders_emits_once(panel):
    callback = Mock()

    panel.options_changed.connect(callback)

    panel.set_encoders(("first", "second"))

    callback.assert_called_once_with()


def test_duplicate_encoder_names_removed(panel):
    panel.set_encoders(
        ("first", "first", "second")
    )

    assert panel._encoder_combo.count() == 2


def test_quality_changed_signal(video):
    video.set_mode(StreamMode.ENCODE)

    callback = Mock()

    video.options_changed.connect(callback)

    video._quality.setValue(23)

    callback.assert_called_once_with()


def test_video_missing_encoder_disables_bitrate(video):
    video.set_mode(StreamMode.ENCODE)
    video.set_encoders(())

    assert not video._bit_rate.isEnabled()
    assert not video._quality.isEnabled()
    assert not video._preset_combo.isEnabled()


def test_video_refresh_preserves_settings(video):
    video.set_mode(StreamMode.ENCODE)
    video._quality.setValue(23)
    video._width.setValue(1280)

    video.set_encoders(
        ("libx265", "libx264")
    )

    assert video.encoder == "libx264"
    assert video.options().quality == 23
    assert video.options().width == 1280


def test_switching_encoder_resolves_rate_conflict(video):
    video.set_mode(StreamMode.ENCODE)

    video.set_encoder("libx264")
    video._quality.setValue(23)

    video.set_encoder("mpeg4")
    video._bit_rate.setValue(2_000)

    video.set_encoder("libx264")

    assert video._quality.value() == -1

    assert video._bit_rate.isEnabled()
    assert not video._quality.isEnabled()

    options = video.options()

    assert options.quality is None
    assert options.bit_rate == 2_000_000


def test_quality_available_after_conflict_reset(video):
    video.set_mode(StreamMode.ENCODE)

    video.set_encoder("libx264")
    video._quality.setValue(23)

    video.set_encoder("mpeg4")
    video._bit_rate.setValue(2_000)

    video.set_encoder("libx264")

    video._bit_rate.setValue(0)

    assert video._quality.isEnabled()
    assert video._bit_rate.isEnabled()


def test_bitrate_emits_once(video):
    video.set_mode(StreamMode.ENCODE)

    callback = Mock()

    video.options_changed.connect(callback)

    video._bit_rate.setValue(2_000)

    callback.assert_called_once_with()


def test_bitrate_updates_controls_before_signal(video):
    video.set_mode(StreamMode.ENCODE)

    states = []

    video.options_changed.connect(
        lambda: states.append(
            video._quality.isEnabled()
        )
    )

    video._bit_rate.setValue(2_000)

    assert states == [False]


def test_encoder_switch_preserves_quality_without_bitrate(video):
    video.set_mode(StreamMode.ENCODE)

    video.set_encoder("libx264")
    video._quality.setValue(23)

    video.set_encoder("mpeg4")
    video.set_encoder("libx264")

    assert video.options().quality == 23
    assert not video._bit_rate.isEnabled()


def test_ffv1_disables_bitrate(video):
    video.set_mode(StreamMode.ENCODE)
    video.set_encoder("ffv1")

    assert not video._bit_rate.isEnabled()
    assert not video._quality.isEnabled()
    assert not video._preset_combo.isEnabled()

    assert video._width.isEnabled()
    assert video._height.isEnabled()
    assert video._frame_rate.isEnabled()


def test_ffv1_omits_stored_bitrate(video):
    video.set_mode(StreamMode.ENCODE)
    video._bit_rate.setValue(2500)

    video.set_encoder("ffv1")

    assert video.options().bit_rate is None


def test_ffv1_restores_previous_bitrate(video):
    video.set_mode(StreamMode.ENCODE)
    video._bit_rate.setValue(2500)

    video.set_encoder("ffv1")
    video.set_encoder("libx264")

    assert video._bit_rate.isEnabled()
    assert video.options().bit_rate == 2_500_000


def test_video_policy_preserves_shared_parameters(video):
    video.set_mode(StreamMode.ENCODE)

    video._width.setValue(1280)
    video._height.setValue(720)
    video._frame_rate.setValue(30)

    video.set_encoder("ffv1")

    options = video.options()

    assert options.width == 1280
    assert options.height == 720
    assert options.frame_rate == 30


def test_video_compatible_encoder_preserves_quality(video):
    video.set_mode(StreamMode.ENCODE)

    video._quality.setValue(23)
    video._preset_combo.setCurrentText("slow")

    video.set_encoder("libx265")

    options = video.options()

    assert options.quality == 23
    assert options.preset == "slow"


def test_video_restores_private_parameters(video):
    video.set_mode(StreamMode.ENCODE)

    video._quality.setValue(23)
    video._preset_combo.setCurrentText("slow")

    video.set_encoder("ffv1")

    assert video.options().quality is None
    assert video.options().preset is None

    video.set_encoder("libx264")

    assert video.options().quality == 23
    assert video.options().preset == "slow"


def test_video_policy_refreshes_after_encoder_replacement(
    video,
):
    video.set_mode(StreamMode.ENCODE)

    video.set_encoders(("ffv1",))
    video.set_encoder("ffv1")

    assert not video._bit_rate.isEnabled()
    assert not video._quality.isEnabled()
    assert not video._preset_combo.isEnabled()


@pytest.mark.parametrize(
    "encoder",
    [
        "flac",
        "alac",
        "pcm_s16le",
        "pcm_s24le",
        "pcm_s32le",
    ],
)
def test_lossless_audio_disables_bitrate(
    audio,
    encoder,
):
    audio.set_mode(StreamMode.ENCODE)
    audio.set_encoder(encoder)

    assert not audio._bit_rate.isEnabled()

    assert audio._sample_rate.isEnabled()
    assert audio._channels.isEnabled()


@pytest.mark.parametrize(
    "encoder",
    [
        "flac",
        "alac",
        "pcm_s16le",
    ],
)
def test_lossless_audio_omits_stored_bitrate(
    audio,
    encoder,
):
    audio.set_mode(StreamMode.ENCODE)
    audio._bit_rate.setValue(192)

    audio.set_encoder(encoder)

    assert audio.options().bit_rate is None


def test_audio_restores_previous_bitrate(audio):
    audio.set_mode(StreamMode.ENCODE)
    audio._bit_rate.setValue(192)

    audio.set_encoder("flac")
    audio.set_encoder("aac")

    assert audio._bit_rate.isEnabled()
    assert audio.options().bit_rate == 192_000


def test_lossless_audio_preserves_shared_parameters(
    audio,
):
    audio.set_mode(StreamMode.ENCODE)

    audio._sample_rate.setValue(48_000)
    audio._channels.setValue(2)

    audio.set_encoder("flac")

    options = audio.options()

    assert options.sample_rate == 48_000
    assert options.channels == 2


def test_audio_policy_refreshes_after_encoder_replacement(
    audio,
):
    audio.set_mode(StreamMode.ENCODE)

    audio.set_encoders(("flac",))
    audio.set_encoder("flac")

    assert not audio._bit_rate.isEnabled()


def test_audio_policy_encoder_change_emits_once(audio):
    audio.set_mode(StreamMode.ENCODE)
    audio._bit_rate.setValue(192)

    callback = Mock()

    audio.options_changed.connect(callback)

    audio.set_encoder("flac")

    callback.assert_called_once_with()


def test_video_policy_encoder_change_emits_once(video):
    video.set_mode(StreamMode.ENCODE)
    video._quality.setValue(23)

    callback = Mock()

    video.options_changed.connect(callback)

    video.set_encoder("ffv1")

    callback.assert_called_once_with()