"""Tests for conversion workspace compatibility."""

from unittest.mock import Mock

import pytest

from xenon.core.conversion import StreamMode
from xenon.core.errors import ValidationError
from xenon.core.events import EventBus

from xenon.core.event_types import (
    FFmpegCapabilitiesChanged,
)

from xenon.core.ffmpeg_capabilities import CodecType

from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
    VideoStream,
)

from xenon.core.tasks import Task, TaskManager

from xenon.core.tool_availability import (
    ToolAvailabilityStatus,
)

from xenon.gui.pages.convert import ConvertPage

from xenon.services.conversion import ConversionService

from xenon.services.ffmpeg_capabilities import (
    FFmpegCapabilityService,
)

from xenon.services.media_probe import MediaProbeService


ENCODERS = {
    CodecType.VIDEO: (
        "libx264",
        "libx265",
        "libvpx-vp9",
        "libvpx",
        "ffv1",
    ),
    CodecType.AUDIO: (
        "aac",
        "libopus",
        "libvorbis",
        "libmp3lame",
        "flac",
        "pcm_s16le",
    ),
    CodecType.SUBTITLE: (
        "mov_text",
        "srt",
        "webvtt",
    ),
}


MUXERS = (
    "mp4",
    "matroska",
    "webm",
    "mp3",
    "flac",
    "wav",
)


from types import SimpleNamespace


def make_availability(
    encoders=None,
    muxers=MUXERS,
):
    if encoders is None:
        encoders = ENCODERS

    capabilities = Mock()

    capabilities.get_encoders.side_effect = (
        lambda codec_type: tuple(
            SimpleNamespace(
                name=name,
                codec_type=codec_type,
            )
            for name in encoders.get(
                codec_type,
                (),
            )
        )
    )

    capabilities.encoders = tuple(
        name
        for names in encoders.values()
        for name in names
    )

    capabilities.find_muxer.side_effect = (
        lambda name: object()
        if name in muxers
        else None
    )

    return SimpleNamespace(
        status=ToolAvailabilityStatus.AVAILABLE,
        is_available=True,
        is_checking=False,
        capabilities=capabilities,
        error=None,
    )

@pytest.fixture
def compatibility(qt_app, tmp_path):
    bus = EventBus()
    manager = TaskManager(bus)

    capability_service = Mock(
        spec=FFmpegCapabilityService
    )

    capability_service.availability = (
        make_availability()
    )

    probe_service = Mock(spec=MediaProbeService)

    conversion_service = Mock(
        spec=ConversionService
    )

    def submit(path):
        task = Task(name=f"Inspect {path.name}")

        manager.register(task)
        manager.start(task.id)

        return task

    probe_service.submit.side_effect = submit

    page = ConvertPage(
        event_bus=bus,
        task_manager=manager,
        capability_service=capability_service,
        conversion_service=conversion_service,
        media_probe_service=probe_service,
    )

    source = tmp_path / "input.mkv"
    source.write_bytes(b"media")

    yield (
        page,
        manager,
        bus,
        capability_service,
        source,
    )

    page.dispose()
    page.close()
    page.deleteLater()

    manager.shutdown()


def select_container(page, extension):
    index = next(
        index
        for index in range(
            page._container_combo.count()
        )
        if (
            page._container_combo
            .itemData(index).extension == extension
        )
    )

    page._container_combo.setCurrentIndex(index)


def inspect_source(
    compatibility,
    *,
    video_codec="h264",
    audio_codec="aac",
):
    page, manager, _, _, source = compatibility

    streams = []

    if video_codec is not None:
        streams.append(
            VideoStream(
                index=len(streams),
                codec_type="video",
                codec_name=video_codec,
            )
        )

    if audio_codec is not None:
        streams.append(
            AudioStream(
                index=len(streams),
                codec_type="audio",
                codec_name=audio_codec,
            )
        )

    page.select_file(source)

    task = manager.get(page._probe_task_id)

    assert task is not None

    task.result = MediaInfo(
        format=MediaFormat(
            filename=str(source),
        ),
        streams=tuple(streams),
    )

    manager.complete(task.id)


def refresh_capabilities(
    compatibility,
    encoders,
    muxers=MUXERS,
):
    _, _, bus, service, _ = compatibility

    service.availability = make_availability(
        encoders,
        muxers,
    )

    bus.publish(
        FFmpegCapabilitiesChanged()
    )

def test_compatibility_enabled(compatibility):
    page, *_ = compatibility

    assert page.compatibility_enabled


def test_initial_profile(compatibility):
    page, *_ = compatibility

    assert page.compatibility_profile.extension == (
        ".mp4"
    )


def test_full_encoder_inventory_retained(
    compatibility,
):
    page, *_ = compatibility

    assert set(
        page._available_encoders[CodecType.VIDEO]
    ) == set(ENCODERS[CodecType.VIDEO])


def test_mp4_video_encoders(compatibility):
    page, *_ = compatibility

    assert page._video_panel.available_encoders == (
        "libx264",
        "libx265",
    )


def test_mp4_audio_encoders(compatibility):
    page, *_ = compatibility

    assert page._audio_panel.available_encoders == (
        "aac",
        "libmp3lame",
    )


def test_mp4_subtitle_encoders(compatibility):
    page, *_ = compatibility

    assert page._subtitle_panel.available_encoders == (
        "mov_text",
    )


def test_webm_encoder_filtering(compatibility):
    page, *_ = compatibility

    select_container(page, ".webm")

    assert page._video_panel.available_encoders == (
        "libvpx-vp9",
        "libvpx",
    )

    assert page._audio_panel.available_encoders == (
        "libopus",
        "libvorbis",
    )


def test_audio_only_encoder_filtering(
    compatibility,
):
    page, *_ = compatibility

    select_container(page, ".mp3")

    assert page._video_panel.available_encoders == ()
    assert page._subtitle_panel.available_encoders == ()

    assert page._audio_panel.available_encoders == (
        "libmp3lame",
    )


def test_switching_restores_encoder_inventory(
    compatibility,
):
    page, *_ = compatibility

    select_container(page, ".webm")
    select_container(page, ".mp4")

    assert page._video_panel.available_encoders == (
        "libx264",
        "libx265",
    )


def test_compatible_source_defaults_to_copy(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    assert page._video_panel.mode == StreamMode.COPY
    assert page._audio_panel.mode == StreamMode.COPY
    assert page._convert_button.isEnabled()


def test_incompatible_source_defaults_to_encode(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(
        compatibility,
        video_codec="vp9",
        audio_codec="opus",
    )

    assert page._video_panel.mode == StreamMode.ENCODE
    assert page._video_panel.encoder == "libx264"

    assert page._audio_panel.mode == StreamMode.ENCODE
    assert page._audio_panel.encoder == "aac"


def test_webm_automatic_configuration(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    select_container(page, ".webm")

    assert page._video_panel.mode == StreamMode.ENCODE
    assert page._video_panel.encoder == "libvpx-vp9"

    assert page._audio_panel.mode == StreamMode.ENCODE
    assert page._audio_panel.encoder == "libopus"

    assert page._convert_button.isEnabled()


def test_mp3_automatic_configuration(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    select_container(page, ".mp3")

    assert page._video_panel.mode == StreamMode.DISCARD
    assert page._audio_panel.mode == StreamMode.ENCODE
    assert page._audio_panel.encoder == "libmp3lame"

    assert not page._video_panel.isEnabled()
    assert page._audio_panel.isEnabled()


def test_flac_automatic_configuration(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    select_container(page, ".flac")

    assert page._video_panel.mode == StreamMode.DISCARD
    assert page._audio_panel.mode == StreamMode.ENCODE
    assert page._audio_panel.encoder == "flac"


def test_compatible_audio_only_source(
    compatibility,
):
    page, *_ = compatibility

    select_container(page, ".wav")

    inspect_source(
        compatibility,
        video_codec=None,
        audio_codec="pcm_s16le",
    )

    assert page._audio_panel.mode == StreamMode.COPY
    assert page._convert_button.isEnabled()


def test_missing_audio_blocks_audio_only_output(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(
        compatibility,
        audio_codec=None,
    )

    select_container(page, ".mp3")

    assert not page._convert_button.isEnabled()


def test_container_selected_before_inspection(
    compatibility,
):
    page, *_ = compatibility

    select_container(page, ".webm")

    inspect_source(compatibility)

    assert page._video_panel.encoder == "libvpx-vp9"
    assert page._audio_panel.encoder == "libopus"


def test_preserve_compatible_copy(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    select_container(page, ".mkv")

    assert page._video_panel.mode == StreamMode.COPY
    assert page._audio_panel.mode == StreamMode.COPY


def test_preserve_compatible_encoder(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    page._video_panel.set_mode(
        StreamMode.ENCODE
    )

    page._video_panel.set_encoder(
        "libx265"
    )

    select_container(page, ".mkv")

    assert page._video_panel.mode == StreamMode.ENCODE
    assert page._video_panel.encoder == "libx265"


def test_preserve_manual_discard(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    page._video_panel.set_mode(
        StreamMode.DISCARD
    )

    select_container(page, ".mkv")

    assert page._video_panel.mode == StreamMode.DISCARD


def test_restore_automatically_discarded_video(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    select_container(page, ".mp3")
    select_container(page, ".mp4")

    assert page._video_panel.mode == StreamMode.COPY
    assert page._video_panel.isEnabled()


def test_manual_discard_survives_audio_only_format(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    page._video_panel.set_mode(
        StreamMode.DISCARD
    )

    select_container(page, ".mp3")
    select_container(page, ".mp4")

    assert page._video_panel.mode == StreamMode.DISCARD


def test_new_input_resets_manual_discard(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    page._video_panel.set_mode(
        StreamMode.DISCARD
    )

    inspect_source(compatibility)

    assert page._video_panel.mode == StreamMode.COPY


def test_refresh_preserves_compatible_encoder(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    page._video_panel.set_mode(
        StreamMode.ENCODE
    )

    page._video_panel.set_encoder("libx265")

    refresh_capabilities(
        compatibility,
        ENCODERS,
    )

    assert page._video_panel.encoder == "libx265"


def test_refresh_replaces_unavailable_encoder(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(
        compatibility,
        video_codec="vp9",
    )

    encoders = {
        **ENCODERS,
        CodecType.VIDEO: ("libx265",),
    }

    refresh_capabilities(
        compatibility,
        encoders,
    )

    assert page._video_panel.mode == StreamMode.ENCODE
    assert page._video_panel.encoder == "libx265"


def test_missing_compatible_encoder_blocks_conversion(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(
        compatibility,
        video_codec="vp9",
    )

    encoders = {
        **ENCODERS,
        CodecType.VIDEO: ("ffv1",),
    }

    refresh_capabilities(
        compatibility,
        encoders,
    )

    assert page._video_panel.mode == StreamMode.ENCODE
    assert page._video_panel.encoder is None

    assert not page._convert_button.isEnabled()


def test_encoder_restored_after_refresh(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(
        compatibility,
        video_codec="vp9",
    )

    refresh_capabilities(
        compatibility,
        {
            **ENCODERS,
            CodecType.VIDEO: (),
        },
    )

    refresh_capabilities(
        compatibility,
        ENCODERS,
    )

    assert page._video_panel.encoder == "libx264"
    assert page._convert_button.isEnabled()


def test_removed_container_blocks_conversion(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    refresh_capabilities(
        compatibility,
        ENCODERS,
        muxers=("webm",),
    )

    assert page.compatibility_profile is None
    assert not page._convert_button.isEnabled()
    assert not page._video_panel.isEnabled()


def test_incompatible_copy_rejected(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    select_container(page, ".webm")

    page._video_panel.set_mode(
        StreamMode.COPY
    )

    with pytest.raises(
        ValidationError,
        match="Cannot copy video codec",
    ):
        page.build_request()


def test_incompatible_copy_disables_conversion(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    select_container(page, ".webm")

    page._video_panel.set_mode(
        StreamMode.COPY
    )

    assert not page._convert_button.isEnabled()


def test_validation_message_displayed(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    select_container(page, ".webm")

    page._video_panel.set_mode(
        StreamMode.COPY
    )

    assert (
        "Cannot copy video codec"
        in page._configuration_status.text()
    )

    assert not page._configuration_status.isHidden()


def test_validation_message_cleared(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    select_container(page, ".webm")

    page._video_panel.set_mode(
        StreamMode.COPY
    )

    page._video_panel.set_mode(
        StreamMode.ENCODE
    )

    assert page._configuration_status.isHidden()
    assert page._convert_button.isEnabled()


def test_missing_encoder_validation_message(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(
        compatibility,
        video_codec="vp9",
    )

    refresh_capabilities(
        compatibility,
        {
            **ENCODERS,
            CodecType.VIDEO: (),
        },
    )

    assert (
        "No compatible video encoder"
        in page._configuration_status.text()
    )


def test_request_uses_recommended_encoders(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    select_container(page, ".webm")

    request = page.build_request()

    assert request.container == "webm"

    assert request.video.mode == StreamMode.ENCODE
    assert request.video.encoder == "libvpx-vp9"

    assert request.audio.mode == StreamMode.ENCODE
    assert request.audio.encoder == "libopus"


def test_encode_mode_survives_incompatible_encoder(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    page._video_panel.set_mode(StreamMode.ENCODE)
    page._video_panel.set_encoder("libx264")

    select_container(page, ".webm")

    assert page._video_panel.mode == StreamMode.ENCODE

    assert (
        page._video_panel.encoder
        == "libvpx-vp9"
    )


def test_encode_mode_survives_copy_compatible_container(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    select_container(page, ".webm")

    page._video_panel.set_mode(StreamMode.ENCODE)
    page._video_panel.set_encoder("libvpx-vp9")

    select_container(page, ".mp4")

    assert page._video_panel.mode == StreamMode.ENCODE
    assert page._video_panel.encoder == "libx264"


def test_forced_discard_restores_encode_mode(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    page._video_panel.set_mode(StreamMode.ENCODE)
    page._video_panel.set_encoder("libx265")

    select_container(page, ".mp3")

    assert page._video_panel.mode == StreamMode.DISCARD

    select_container(page, ".mp4")

    assert page._video_panel.mode == StreamMode.ENCODE
    assert page._video_panel.encoder == "libx265"


def test_forced_discard_preserves_encoding_parameters(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    panel = page._video_panel

    panel.set_mode(StreamMode.ENCODE)
    panel.set_encoder("libx265")

    panel._quality.setValue(24)
    panel._preset_combo.setCurrentText("slow")
    panel._width.setValue(1280)

    previous = panel.options()

    select_container(page, ".mp3")
    select_container(page, ".mp4")

    assert panel.options() == previous


def test_multiple_unsupported_containers_preserve_mode(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    panel = page._video_panel

    panel.set_mode(StreamMode.ENCODE)
    panel.set_encoder("libx265")

    select_container(page, ".mp3")
    select_container(page, ".flac")
    select_container(page, ".wav")
    select_container(page, ".mp4")

    assert panel.mode == StreamMode.ENCODE
    assert panel.encoder == "libx265"


def test_forced_discard_restores_compatible_replacement(
    compatibility,
):
    page, *_ = compatibility

    inspect_source(compatibility)

    panel = page._video_panel

    panel.set_mode(StreamMode.ENCODE)
    panel.set_encoder("libx265")

    select_container(page, ".mp3")
    select_container(page, ".webm")

    assert panel.mode == StreamMode.ENCODE
    assert panel.encoder == "libvpx-vp9"