"""Models describing FFmpeg build capabilities."""

from dataclasses import dataclass
from enum import StrEnum


class CodecType(StrEnum):
    VIDEO = "video"
    AUDIO = "audio"
    SUBTITLE = "subtitle"


@dataclass(frozen=True)
class CodecCapability:
    """An available encoder or decoder."""

    name: str
    codec_type: CodecType
    description: str
    flags: str


@dataclass(frozen=True)
class FormatCapability:
    """An available muxer or demuxer."""

    names: tuple[str, ...]
    description: str

    @property
    def name(self) -> str:
        """Return the primary listed format name."""

        return self.names[0]

    def matches(self, name: str) -> bool:
        return name in self.names


@dataclass(frozen=True)
class FFmpegCapabilities:
    """Capabilities reported by an FFmpeg installation."""

    encoders: tuple[CodecCapability, ...] = ()
    decoders: tuple[CodecCapability, ...] = ()

    muxers: tuple[FormatCapability, ...] = ()
    demuxers: tuple[FormatCapability, ...] = ()

    hardware_accelerators: tuple[str, ...] = ()

    @property
    def video_encoders(self) -> tuple[CodecCapability, ...]:
        return self.get_encoders(CodecType.VIDEO)

    @property
    def audio_encoders(self) -> tuple[CodecCapability, ...]:
        return self.get_encoders(CodecType.AUDIO)

    @property
    def subtitle_encoders(self) -> tuple[CodecCapability, ...]:
        return self.get_encoders(CodecType.SUBTITLE)

    def get_encoders(
        self,
        codec_type: CodecType,
    ) -> tuple[CodecCapability, ...]:
        return tuple(
            encoder
            for encoder in self.encoders
            if encoder.codec_type == codec_type
        )

    def get_decoders(
        self,
        codec_type: CodecType,
    ) -> tuple[CodecCapability, ...]:
        return tuple(
            decoder
            for decoder in self.decoders
            if decoder.codec_type == codec_type
        )

    def find_encoder(
        self,
        name: str,
    ) -> CodecCapability | None:
        return next(
            (
                encoder
                for encoder in self.encoders
                if encoder.name == name
            ),
            None,
        )

    def find_decoder(
        self,
        name: str,
    ) -> CodecCapability | None:
        return next(
            (
                decoder
                for decoder in self.decoders
                if decoder.name == name
            ),
            None,
        )

    def find_muxer(
        self,
        name: str,
    ) -> FormatCapability | None:
        return next(
            (
                muxer
                for muxer in self.muxers
                if muxer.matches(name)
            ),
            None,
        )

    def find_demuxer(
        self,
        name: str,
    ) -> FormatCapability | None:
        return next(
            (
                demuxer
                for demuxer in self.demuxers
                if demuxer.matches(name)
            ),
            None,
        )

    def supports_hardware_accelerator(
        self,
        name: str,
    ) -> bool:
        return name in self.hardware_accelerators