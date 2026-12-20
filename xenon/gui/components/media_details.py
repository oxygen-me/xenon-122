"""Structured presentation of media inspection results."""

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHeaderView,
    QMenu,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from xenon.core.media import (
    AudioStream,
    MediaInfo,
    MediaStream,
    VideoStream,
)
from xenon.gui.formatting import (
    format_bit_rate,
    format_duration,
    format_file_size,
    format_frame_rate,
    format_resolution,
    format_sample_rate,
    format_value,
)
from xenon.gui.tree_text import (
    serialize_item,
    serialize_tree,
)


class MediaDetails(QTreeWidget):
    """Displays container, stream and metadata information."""

    def __init__(
        self,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setObjectName("mediaDetails")

        self.setColumnCount(2)
        self.setHeaderLabels(["property", "value"])

        self.setAlternatingRowColors(True)
        self.setUniformRowHeights(True)
        self.setRootIsDecorated(True)

        self.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        self.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )

        self.header().setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Interactive,
        )

        self.header().setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Stretch,
        )

        self.setColumnWidth(0, 260)
        self.header().setMinimumSectionSize(120)

        self.setTextElideMode(
            Qt.TextElideMode.ElideRight
        )

        self.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )

        self.customContextMenuRequested.connect(
            self._show_context_menu
        )

    def set_media(self, media: MediaInfo) -> None:
        self.setUpdatesEnabled(False)

        try:
            self.clear()

            self._add_container(media)

            for stream in media.streams:
                self._add_stream(stream)

            for index in range(self.topLevelItemCount()):
                section = self.topLevelItem(index)
                section.setExpanded(True)

        finally:
            self.setUpdatesEnabled(True)

        self.scrollToTop()

    def _add_container(self, media: MediaInfo) -> None:
        container = media.format

        section = self._add_section("container")

        self._add_property(
            section, "file", container.filename
        )

        self._add_property(
            section, "format", container.format_name
        )

        self._add_property(
            section,
            "format description",
            container.format_long_name,
        )

        self._add_property(
            section,
            "duration",
            format_duration(container.duration),
        )

        self._add_property(
            section,
            "file size",
            format_file_size(container.size),
        )

        self._add_property(
            section,
            "bit rate",
            format_bit_rate(container.bit_rate),
        )

        self._add_tags(section, container.tags)

    def _add_stream(self, stream: MediaStream) -> None:
        section = self._add_section(
            f"stream {stream.index} · {stream.codec_type}"
        )

        self._add_property(
            section, "index", stream.index
        )

        self._add_property(
            section, "type", stream.codec_type
        )

        self._add_property(
            section, "codec", stream.codec_name
        )

        self._add_property(
            section,
            "codec description",
            stream.codec_long_name,
        )

        self._add_property(
            section,
            "duration",
            format_duration(stream.duration),
        )

        self._add_property(
            section,
            "bit rate",
            format_bit_rate(stream.bit_rate),
        )

        if isinstance(stream, VideoStream):
            self._add_video_properties(section, stream)

        elif isinstance(stream, AudioStream):
            self._add_audio_properties(section, stream)

        self._add_tags(section, stream.tags)

    def _add_video_properties(
        self,
        section: QTreeWidgetItem,
        stream: VideoStream,
    ) -> None:
        self._add_property(
            section,
            "resolution",
            format_resolution(
                stream.width,
                stream.height,
            ),
        )

        self._add_property(
            section,
            "frame rate",
            format_frame_rate(stream.frame_rate),
        )

        self._add_property(
            section,
            "pixel format",
            stream.pixel_format,
        )

        self._add_property(
            section,
            "aspect ratio",
            stream.aspect_ratio,
        )

    def _add_audio_properties(
        self,
        section: QTreeWidgetItem,
        stream: AudioStream,
    ) -> None:
        self._add_property(
            section,
            "sample rate",
            format_sample_rate(stream.sample_rate),
        )

        self._add_property(
            section, "channels", stream.channels
        )

        self._add_property(
            section,
            "channel layout",
            stream.channel_layout,
        )

        self._add_property(
            section,
            "sample format",
            stream.sample_format,
        )

    def _add_tags(
        self,
        parent: QTreeWidgetItem,
        tags: dict[str, str],
    ) -> None:
        if not tags:
            return

        section = QTreeWidgetItem(
            parent,
            ["metadata", ""],
        )

        for key, value in sorted(tags.items()):
            self._add_property(section, key, value)

    def _add_section(
        self,
        title: str,
    ) -> QTreeWidgetItem:
        item = QTreeWidgetItem(
            self,
            [title, ""],
        )

        font = item.font(0)
        font.setBold(True)
        item.setFont(0, font)

        return item

    @staticmethod
    def _add_property(
        parent: QTreeWidgetItem,
        name: str,
        value: object | None,
    ) -> None:
        text = format_value(value)

        item = QTreeWidgetItem(
            parent,
            [name, text],
        )

        item.setToolTip(1, text)

        item.setTextAlignment(
            1,
            Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignVCenter,
        )

    def copy_value(self, item: QTreeWidgetItem) -> None:
        QApplication.clipboard().setText(
            item.text(1)
        )

    def copy_property(self, item: QTreeWidgetItem) -> None:
        QApplication.clipboard().setText(
            serialize_item(item)
        )

    def copy_section(self, item: QTreeWidgetItem) -> None:
        section = item

        while section.parent() is not None:
            section = section.parent()

        QApplication.clipboard().setText(
            serialize_item(section)
        )

    def copy_all(self) -> None:
        if self.topLevelItemCount() == 0:
            return

        QApplication.clipboard().setText(
            serialize_tree(self)
        )

    def _show_context_menu(self, position: QPoint) -> None:
        item = self.itemAt(position)

        menu = QMenu(self)

        if item is not None:
            self.setCurrentItem(item)

            if item.childCount() == 0:
                menu.addAction(
                    "copy value",
                    lambda: self.copy_value(item),
                )

                menu.addAction(
                    "copy property",
                    lambda: self.copy_property(item),
                )

            menu.addAction(
                "copy section",
                lambda: self.copy_section(item),
            )

            menu.addSeparator()

        copy_all_action = menu.addAction(
            "copy all",
            self.copy_all,
        )

        copy_all_action.setEnabled(
            self.topLevelItemCount() > 0
        )

        menu.exec(
            self.viewport().mapToGlobal(position)
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.matches(QKeySequence.StandardKey.Copy):
            item = self.currentItem()

            if item is not None:
                if item.childCount() > 0:
                    self.copy_property(item)
                else:
                    self.copy_value(item)

                event.accept()
                return

        super().keyPressEvent(event)