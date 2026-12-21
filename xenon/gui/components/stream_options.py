"""Configuration panels for conversion streams."""

from PySide6.QtCore import Signal, QSignalBlocker
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QSpinBox,
    QWidget,
)

from xenon.core.conversion import (
    AudioOptions,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)


class StreamOptionsPanel(QWidget):
    """Shared configuration controls for a media stream."""

    options_changed = Signal()

    def __init__(
        self,
        encoders: tuple[str, ...],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._encoding_controls: list[QWidget] = []

        self._layout = QFormLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)

        self._mode_combo = QComboBox()

        self._mode_combo.addItem(
            "copy",
            StreamMode.COPY,
        )

        self._mode_combo.addItem(
            "encode",
            StreamMode.ENCODE,
        )

        self._mode_combo.addItem(
            "discard",
            StreamMode.DISCARD,
        )

        self._layout.addRow(
            "mode",
            self._mode_combo,
        )

        self._encoder_combo = QComboBox()
        self._encoder_combo.addItems(encoders)

        self._add_encoding_control(
            "encoder",
            self._encoder_combo,
        )

        self._mode_combo.currentIndexChanged.connect(
            self._on_mode_changed
        )

        self._encoder_combo.currentIndexChanged.connect(
            self._on_encoder_changed
        )

        self._update_controls()

    @property
    def mode(self) -> StreamMode:
        return self._mode_combo.currentData()

    @property
    def encoder(self) -> str | None:
        if self.mode != StreamMode.ENCODE:
            return None

        return self._encoder_combo.currentText() or None

    def set_mode(self, mode: StreamMode) -> None:
        index = self._mode_combo.findData(mode)

        if index < 0:
            raise ValueError(
                f"Unsupported stream mode: {mode}"
            )

        self._mode_combo.setCurrentIndex(index)

    def set_encoder(self, encoder: str) -> None:
        index = self._encoder_combo.findText(encoder)

        if index < 0:
            raise ValueError(
                f"Unsupported encoder: {encoder}"
            )

        self._encoder_combo.setCurrentIndex(index)

    def _add_encoding_control(
        self,
        label: str,
        control: QWidget,
    ) -> None:
        self._encoding_controls.append(control)

        self._layout.addRow(label, control)

        control.setEnabled(
            self.mode == StreamMode.ENCODE
        )

    def _create_integer_control(
        self,
        label: str,
        maximum: int,
        *,
        suffix: str = "",
    ) -> QSpinBox:
        control = QSpinBox()

        control.setRange(0, maximum)
        control.setSpecialValueText("automatic")
        control.setSuffix(suffix)

        self._add_encoding_control(label, control)

        control.valueChanged.connect(
            self._emit_options_changed
        )

        return control

    def _create_decimal_control(
        self,
        label: str,
        maximum: float,
        *,
        decimals: int = 2,
        suffix: str = "",
    ) -> QDoubleSpinBox:
        control = QDoubleSpinBox()

        control.setDecimals(decimals)
        control.setRange(0, maximum)
        control.setSpecialValueText("automatic")
        control.setSuffix(suffix)

        self._add_encoding_control(label, control)

        control.valueChanged.connect(
            self._emit_options_changed
        )

        return control

    def _on_mode_changed(self, index: int) -> None:
        self._update_controls()
        self.options_changed.emit()

    def _on_encoder_changed(self, index: int) -> None:
        self._update_controls()
        self.options_changed.emit()

    def _emit_options_changed(self, *_args) -> None:
        self.options_changed.emit()

    def _update_controls(self) -> None:
        encoding = self.mode == StreamMode.ENCODE

        has_encoders = self._encoder_combo.count() > 0

        has_selection = (
                self._encoder_combo.currentIndex() >= 0
        )

        for control in self._encoding_controls:
            control.setEnabled(
                encoding and has_selection
            )

        self._encoder_combo.setEnabled(
            encoding and has_encoders
        )

    def set_encoders(
        self,
        encoders: tuple[str, ...],
    ) -> None:
        """Replace available encoders and retain valid selections."""

        previous = self._encoder_combo.currentText()
        names = tuple(dict.fromkeys(encoders))

        with QSignalBlocker(self._encoder_combo):
            self._encoder_combo.clear()
            self._encoder_combo.addItems(names)

            index = self._encoder_combo.findText(previous)

            if index >= 0:
                self._encoder_combo.setCurrentIndex(index)

            elif previous:
                self._encoder_combo.setCurrentIndex(-1)

        self._update_controls()
        self.options_changed.emit()

    @property
    def available_encoders(self) -> tuple[str, ...]:
        return tuple(
            self._encoder_combo.itemText(index)
            for index in range(
                self._encoder_combo.count()
            )
        )

    @property
    def selected_encoder(self) -> str | None:
        return (
            self._encoder_combo.currentText()
            or None
        )

    def clear_encoder(self) -> None:
        self._encoder_combo.setCurrentIndex(-1)


VIDEO_ENCODERS = (
    "libx264",
    "libx265",
    "libvpx",
    "libvpx-vp9",
    "libaom-av1",
    "libsvtav1",
    "mpeg4",
    "mpeg2video",
    "ffv1",
)

VIDEO_PRESETS = (
    "automatic",
    "ultrafast",
    "superfast",
    "veryfast",
    "faster",
    "fast",
    "medium",
    "slow",
    "slower",
    "veryslow",
    "placebo",
)

QUALITY_ENCODERS = frozenset(
    {"libx264", "libx265"}
)


class VideoOptionsPanel(StreamOptionsPanel):
    """Configure video stream conversion."""

    def __init__(
            self,
            parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            VIDEO_ENCODERS,
            parent,
        )

        self._bit_rate = self._create_integer_control(
            "bitrate",
            1_000_000,
            suffix=" kb/s",
        )

        self._bit_rate.valueChanged.disconnect(
            self._emit_options_changed
        )

        self._quality = QDoubleSpinBox()

        self._quality.setDecimals(1)
        self._quality.setRange(-1, 51)
        self._quality.setSingleStep(1)
        self._quality.setSpecialValueText("automatic")
        self._quality.setValue(-1)

        self._add_encoding_control(
            "quality (CRF)",
            self._quality,
        )

        self._quality.valueChanged.connect(
            self._on_quality_changed
        )

        self._bit_rate.valueChanged.connect(
            self._on_rate_control_changed
        )

        self._preset_combo = QComboBox()
        self._preset_combo.addItems(VIDEO_PRESETS)

        self._add_encoding_control(
            "preset",
            self._preset_combo,
        )

        self._preset_combo.currentIndexChanged.connect(
            self._emit_options_changed
        )

        self._width = self._create_integer_control(
            "width",
            16_384,
            suffix=" px",
        )

        self._height = self._create_integer_control(
            "height",
            16_384,
            suffix=" px",
        )

        self._frame_rate = self._create_decimal_control(
            "frame rate",
            1_000,
            decimals=3,
            suffix=" fps",
        )

        self._update_controls()

    def _on_rate_control_changed(self, *_args) -> None:
        self._update_controls()
        self.options_changed.emit()

    def _on_quality_changed(self, *_args) -> None:
        self._update_controls()
        self.options_changed.emit()

    def _update_controls(self) -> None:
        super()._update_controls()

        if not hasattr(self, "_preset_combo"):
            return

        encoding = (
                self.mode == StreamMode.ENCODE
                and self.encoder is not None
        )

        supports_quality = (
                encoding
                and self.encoder in QUALITY_ENCODERS
        )

        if (
                supports_quality
                and self._bit_rate.value() > 0
                and self._quality.value() >= 0
        ):
            with QSignalBlocker(self._quality):
                self._quality.setValue(-1)

        self._quality.setEnabled(
            supports_quality
            and self._bit_rate.value() == 0
        )

        self._preset_combo.setEnabled(
            supports_quality
        )

        self._bit_rate.setEnabled(
            encoding
            and (
                    not supports_quality
                    or self._quality.value() < 0
            )
        )

    def options(self) -> VideoOptions:
        if self.mode != StreamMode.ENCODE:
            return VideoOptions(mode=self.mode)

        supports_quality = (
            self.encoder in QUALITY_ENCODERS
        )

        quality = None
        preset = None

        if supports_quality:
            if self._quality.value() >= 0:
                quality = self._quality.value()

            if self._preset_combo.currentIndex() > 0:
                preset = (
                    self._preset_combo.currentText()
                )

        bit_rate = (
            self._bit_rate.value() * 1_000
            if self._bit_rate.value() > 0
            else None
        )

        if quality is not None:
            bit_rate = None

        return VideoOptions(
            mode=self.mode,
            encoder=self.encoder,
            bit_rate=bit_rate,
            quality=quality,
            preset=preset,
            width=self._width.value() or None,
            height=self._height.value() or None,
            frame_rate=self._frame_rate.value() or None,
        )


AUDIO_ENCODERS = (
    "aac",
    "libmp3lame",
    "libopus",
    "libvorbis",
    "flac",
    "pcm_s16le",
    "pcm_s24le",
    "pcm_s32le",
    "ac3",
    "eac3",
    "alac",
)


class AudioOptionsPanel(StreamOptionsPanel):
    """Configure audio stream conversion."""

    def __init__(
        self,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            AUDIO_ENCODERS,
            parent,
        )

        self._bit_rate = self._create_integer_control(
            "bitrate",
            10_000,
            suffix=" kb/s",
        )

        self._sample_rate = self._create_integer_control(
            "sample rate",
            384_000,
            suffix=" Hz",
        )

        self._channels = self._create_integer_control(
            "channels",
            32,
        )

        self._update_controls()

    def options(self) -> AudioOptions:
        if self.mode != StreamMode.ENCODE:
            return AudioOptions(mode=self.mode)

        bit_rate = self._bit_rate.value()

        return AudioOptions(
            mode=self.mode,
            encoder=self.encoder,
            bit_rate=(
                bit_rate * 1_000
                if bit_rate > 0
                else None
            ),
            sample_rate=(
                self._sample_rate.value() or None
            ),
            channels=self._channels.value() or None,
        )


SUBTITLE_ENCODERS = (
    "srt",
    "ass",
    "ssa",
    "mov_text",
    "webvtt",
)


class SubtitleOptionsPanel(StreamOptionsPanel):
    """Configure subtitle stream conversion."""

    def __init__(
        self,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            SUBTITLE_ENCODERS,
            parent,
        )

    def options(self) -> SubtitleOptions:
        return SubtitleOptions(
            mode=self.mode,
            encoder=self.encoder,
        )


