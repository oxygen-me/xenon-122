"""Application-wide Qt styling."""

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from xenon.gui.styles.tokens import (
    Colors,
    Dimensions,
    Radius,
    Spacing,
    Typography,
)


def create_palette() -> QPalette:
    palette = QPalette()
    role = QPalette.ColorRole

    colors = {
        role.Window: Colors.BACKGROUND,
        role.WindowText: Colors.TEXT_PRIMARY,
        role.Base: Colors.BACKGROUND,
        role.AlternateBase: Colors.SURFACE,
        role.Text: Colors.TEXT_PRIMARY,
        role.Button: Colors.CONTROL,
        role.ButtonText: Colors.TEXT_PRIMARY,
        role.PlaceholderText: Colors.TEXT_MUTED,
        role.Highlight: Colors.SELECTION,
        role.HighlightedText: Colors.SELECTION_TEXT,
        role.ToolTipBase: Colors.SURFACE,
        role.ToolTipText: Colors.TEXT_PRIMARY,
        role.Light: Colors.HOVER,
        role.Midlight: Colors.CONTROL,
        role.Mid: Colors.BORDER,
        role.Dark: Colors.SIDEBAR,
        role.Shadow: Colors.BACKGROUND,
        role.Link: Colors.TEXT_PRIMARY,
        role.LinkVisited: Colors.TEXT_SECONDARY,
    }

    for color_role, color in colors.items():
        palette.setColor(color_role, QColor(color))

    disabled = QPalette.ColorGroup.Disabled

    for color_role in (
        role.WindowText,
        role.Text,
        role.ButtonText,
        role.PlaceholderText,
    ):
        palette.setColor(
            disabled,
            color_role,
            QColor(Colors.TEXT_DISABLED),
        )

    return palette


def create_stylesheet() -> str:
    return f"""
        /* Base */

        QWidget {{
            color: {Colors.TEXT_PRIMARY};
            selection-background-color: {Colors.SELECTION};
            selection-color: {Colors.SELECTION_TEXT};
        }}

        QMainWindow, QDialog {{
            background-color: {Colors.BACKGROUND};
        }}

        QWidget:disabled {{
            color: {Colors.TEXT_DISABLED};
        }}

        /* Typography */

        QLabel[textRole="secondary"] {{
            color: {Colors.TEXT_SECONDARY};
        }}

        QLabel[textRole="muted"] {{
            color: {Colors.TEXT_MUTED};
        }}

        QLabel[textRole="heading"] {{
            font-size: {Typography.HEADING}px;
            font-weight: 600;
        }}

        QLabel[textRole="subheading"] {{
            font-size: {Typography.SUBHEADING}px;
            font-weight: 600;
        }}

        QLabel[textRole="title"] {{
            font-size: {Typography.TITLE}px;
            font-weight: 600;
        }}

        /* Buttons */

        QPushButton, QToolButton {{
            background-color: {Colors.CONTROL};
            border: 1px solid {Colors.BORDER};
            border-radius: {Radius.CONTROL}px;
            padding: {Spacing.XS}px {Spacing.MD}px;
        }}

        QPushButton:hover, QToolButton:hover {{
            background-color: {Colors.HOVER};
        }}

        QPushButton:pressed, QToolButton:pressed {{
            background-color: {Colors.PRESSED};
        }}

        QPushButton:checked, QToolButton:checked {{
            background-color: {Colors.SELECTED};
        }}

        QPushButton:focus, QToolButton:focus {{
            border-color: {Colors.FOCUS};
        }}

        QPushButton:disabled, QToolButton:disabled {{
            background-color: {Colors.SURFACE};
            color: {Colors.TEXT_DISABLED};
        }}

        /* Text inputs */

        QLineEdit, QPlainTextEdit, QTextEdit,
        QSpinBox, QDoubleSpinBox, QComboBox {{
            background-color: {Colors.SURFACE};
            border: 1px solid {Colors.BORDER};
            border-radius: {Radius.CONTROL}px;
            padding: {Spacing.SM}px;
        }}

        QLineEdit:focus, QPlainTextEdit:focus,
        QTextEdit:focus, QSpinBox:focus,
        QDoubleSpinBox:focus, QComboBox:focus {{
            border-color: {Colors.FOCUS};
        }}

        /* Item views */

        QListView, QTreeView, QTableView {{
            background-color: {Colors.BACKGROUND};
            alternate-background-color: {Colors.SURFACE};
            border: 1px solid {Colors.BORDER};
            border-radius: {Radius.CONTROL}px;
            outline: none;
        }}

        QListView::item:selected,
        QTreeView::item:selected,
        QTableView::item:selected {{
            background-color: {Colors.SELECTED};
            color: {Colors.TEXT_PRIMARY};
        }}

        QHeaderView::section {{
            background-color: {Colors.SURFACE};
            color: {Colors.TEXT_SECONDARY};
            border: none;
            border-bottom: 1px solid {Colors.BORDER};
            padding: {Spacing.SM}px;
        }}

        QTableView {{
            gridline-color: {Colors.BORDER};
        }}

        /* Menus */

        QMenu {{
            background-color: {Colors.SURFACE};
            border: 1px solid {Colors.BORDER};
            padding: {Spacing.XS}px;
        }}

        QMenu::item {{
            padding: {Spacing.SM}px {Spacing.XL}px;
            border-radius: {Radius.CONTROL}px;
        }}

        QMenu::item:selected {{
            background-color: {Colors.HOVER};
        }}

        QMenu::separator {{
            height: 1px;
            background-color: {Colors.BORDER};
            margin: {Spacing.XS}px;
        }}

        /* Tooltips */

        QToolTip {{
            background-color: {Colors.SURFACE};
            color: {Colors.TEXT_PRIMARY};
            border: 1px solid {Colors.BORDER};
            padding: {Spacing.XS}px;
        }}

        /* Scrollbars */

        QScrollBar:vertical {{
            background: transparent;
            width: {Dimensions.SCROLLBAR_WIDTH}px;
            margin: 0;
        }}

        QScrollBar:horizontal {{
            background: transparent;
            height: {Dimensions.SCROLLBAR_WIDTH}px;
            margin: 0;
        }}

        QScrollBar::handle:vertical {{
            background: {Colors.SELECTED};
            border-radius: 4px;
            min-height: 24px;
        }}

        QScrollBar::handle:horizontal {{
            background: {Colors.SELECTED};
            border-radius: 4px;
            min-width: 24px;
        }}

        QScrollBar::handle:hover {{
            background: {Colors.PRESSED};
        }}

        QScrollBar::add-line,
        QScrollBar::sub-line {{
            width: 0;
            height: 0;
        }}

        QScrollBar::add-page,
        QScrollBar::sub-page {{
            background: transparent;
        }}

        /* Progress bars */

        QProgressBar {{
            background-color: {Colors.CONTROL};
            border: 1px solid {Colors.BORDER};
            border-radius: {Radius.CONTROL}px;
            text-align: center;
        }}

        QProgressBar::chunk {{
            background-color: {Colors.TEXT_SECONDARY};
            border-radius: {Radius.CONTROL}px;
        }}
        
        /* Window chrome */

        QWidget#titleBar {{
            background-color: {Colors.BACKGROUND};
        }}

        QLabel#windowTitle {{
            color: {Colors.TEXT_PRIMARY};
            font-weight: 600;
        }}

        QToolButton[windowControl="true"] {{
            background-color: transparent;
            border: none;
            border-radius: 0;
            padding: 0;
        }}

        QToolButton[windowControl="true"]:hover {{
            background-color: {Colors.HOVER};
        }}

        QToolButton[windowControl="true"]:pressed {{
            background-color: {Colors.PRESSED};
        }}

        QToolButton[windowControl="true"]:focus {{
            border: 1px solid {Colors.FOCUS};
        }}

        QToolButton#windowCloseButton:hover {{
            background-color: {Colors.CLOSE_HOVER};
        }}

        QToolButton#windowCloseButton:pressed {{
            background-color: {Colors.CLOSE_PRESSED};
        }}
        
        /* Sidebar */

        QWidget#sidebar {{
            background-color: {Colors.SIDEBAR};
        }}

        QToolButton#sidebarToggle {{
            background-color: transparent;
            border: 1px solid transparent;
            border-radius: {Radius.CONTROL}px;
            padding: 0;
        }}

        QToolButton#sidebarToggle:hover {{
            background-color: {Colors.HOVER};
        }}

        QToolButton#sidebarToggle:pressed {{
            background-color: {Colors.PRESSED};
        }}

        QToolButton#sidebarToggle:focus {{
            border-color: {Colors.FOCUS};
        }}

        QPushButton[navigationItem="true"] {{
            background-color: transparent;
            border: 1px solid transparent;
            border-radius: {Radius.CONTROL}px;
            padding: 0;
        }}

        QPushButton[navigationItem="true"] QLabel {{
            color: {Colors.TEXT_SECONDARY};
            background-color: transparent;
            border: none;
        }}

        QPushButton[navigationItem="true"]:hover {{
            background-color: {Colors.HOVER};
        }}

        QPushButton[navigationItem="true"]:checked {{
            background-color: {Colors.SELECTED};
        }}

        QPushButton[navigationItem="true"]:pressed {{
            background-color: {Colors.PRESSED};
        }}

        QPushButton[navigationItem="true"]:focus {{
            border-color: {Colors.FOCUS};
        }}

        QPushButton[navigationItem="true"]:disabled {{
            background-color: transparent;
            border-color: transparent;
        }}
        
        /* Workspace */

        QStackedWidget#workspace {{
            background-color: {Colors.BACKGROUND};
            border: none;
        }}
        
        /* Status bar */

        QWidget#statusBar {{
            background-color: {Colors.BACKGROUND};
            border-top: 1px solid {Colors.BORDER};
        }}

        QWidget#statusBar QLabel {{
            font-size: {Typography.SMALL}px;
        }}

        QToolButton#statusTasksButton {{
            background-color: transparent;
            color: {Colors.TEXT_SECONDARY};
            border: 1px solid transparent;
            border-radius: {Radius.CONTROL}px;
            font-size: {Typography.SMALL}px;
            padding: 2px {Spacing.SM}px;
        }}

        QToolButton#statusTasksButton:hover {{
            background-color: {Colors.HOVER};
            color: {Colors.TEXT_PRIMARY};
        }}

        QToolButton#statusTasksButton:pressed {{
            background-color: {Colors.PRESSED};
        }}

        QToolButton#statusTasksButton:focus {{
            border-color: {Colors.FOCUS};
        }}

        QToolButton#statusTasksButton:disabled {{
            background-color: transparent;
            color: {Colors.TEXT_MUTED};
        }}
        
        /* Application shell */

        QWidget#shellRoot {{
            background-color: {Colors.BACKGROUND};
        }}
        
        /* Media inspection */

        QLabel#inspectionMessage {{
            color: {Colors.TEXT_SECONDARY};
        }}

        QLabel#inspectionMessage[error="true"] {{
            color: {Colors.ERROR};
        }}

        QTreeWidget#mediaDetails {{
            background-color: {Colors.BACKGROUND};
            alternate-background-color: {Colors.SIDEBAR};
            border: 1px solid {Colors.BORDER};
            border-radius: {Radius.PANEL}px;
            outline: none;
        }}

        QTreeWidget#mediaDetails::item {{
            min-height: 26px;
            padding: 2px 4px;
        }}

        QTreeWidget#mediaDetails::item:selected {{
            background-color: {Colors.SELECTED};
            color: {Colors.TEXT_PRIMARY};
        }}

        QTreeWidget#mediaDetails QHeaderView::section {{
            background-color: {Colors.SURFACE};
            color: {Colors.TEXT_SECONDARY};
            border: none;
            border-bottom: 1px solid {Colors.BORDER};
            padding: {Spacing.SM}px;
        }}
        
        /* File drop overlay */

        QWidget#dropOverlay {{
            background-color: {Colors.OVERLAY};
        }}

        QWidget#dropOverlayPanel {{
            background-color: {Colors.SURFACE};
            border: 2px dashed {Colors.FOCUS};
            border-radius: {Radius.PANEL}px;
        }}

        QWidget#dropOverlayPanel QLabel {{
            background-color: transparent;
            border: none;
        }}
        
        /* Background task list */

        QTreeWidget#taskList,
        QTreeWidget#recentTaskList {{
            background-color: {Colors.BACKGROUND};
            alternate-background-color: {Colors.SIDEBAR};
            border: 1px solid {Colors.BORDER};
            border-radius: {Radius.PANEL}px;
            outline: none;
        }}

        QTreeWidget#taskList::item,
        QTreeWidget#recentTaskList::item {{
            min-height: 32px;
            padding: 2px 8px;
        }}

        QTreeWidget#taskList::item:selected,
        QTreeWidget#recentTaskList::item:selected {{
            background-color: {Colors.SELECTED};
            color: {Colors.TEXT_PRIMARY};
        }}

        QTreeWidget#taskList QHeaderView::section,
        QTreeWidget#recentTaskList QHeaderView::section {{
            background-color: {Colors.SURFACE};
            color: {Colors.TEXT_SECONDARY};
            border: none;
            border-bottom: 1px solid {Colors.BORDER};
            padding: {Spacing.SM}px;
        }}

        QLabel#taskErrorMessage {{
            background-color: {Colors.SURFACE};
            color: {Colors.ERROR};
            border: 1px solid {Colors.BORDER};
            border-radius: {Radius.PANEL}px;
            padding: {Spacing.MD}px;
        }}
        
        /* Home page */

        QWidget#metricCard {{
            background-color: {Colors.SURFACE};
            border: 1px solid {Colors.BORDER};
            border-radius: {Radius.PANEL}px;
        }}

        QWidget#metricCard QLabel {{
            background-color: transparent;
            border: none;
        }}

        QPushButton[homeAction="true"] {{
            background-color: {Colors.SURFACE};
            border: 1px solid {Colors.BORDER};
            border-radius: {Radius.PANEL}px;
            padding: {Spacing.LG}px;
            text-align: left;
        }}

        QPushButton[homeAction="true"]:hover {{
            background-color: {Colors.HOVER};
        }}

        QPushButton[homeAction="true"]:pressed {{
            background-color: {Colors.PRESSED};
        }}

        QPushButton[homeAction="true"]:focus {{
            border-color: {Colors.FOCUS};
        }}
        
        /* External tool availability */

        QWidget#ffmpegStatusPanel {{
            background-color: {Colors.SURFACE};
            border: 1px solid {Colors.BORDER};
            border-radius: {Radius.PANEL}px;
        }}      

        QWidget#ffmpegStatusPanel QLabel {{
            background-color: transparent;
            border: none;
        }}

        QLabel#ffmpegAvailabilityStatus {{
            color: {Colors.TEXT_SECONDARY};
        }}

        QLabel#ffmpegAvailabilityStatus[availabilityStatus="available"] {{
            color: {Colors.SUCCESS};
        }}

        QLabel#ffmpegAvailabilityStatus[availabilityStatus="unavailable"] {{
            color: {Colors.WARNING};
        }}

        QLabel#ffmpegAvailabilityStatus[availabilityStatus="error"] {{
            color: {Colors.ERROR};
        }}
        
        QScrollArea#homeScrollArea {{
            background-color: {Colors.BACKGROUND};
            border: none;
        }}

        QScrollArea#homeScrollArea > QWidget > QWidget {{
            background-color: {Colors.BACKGROUND};
        }}
        
        /* Conversion and download workspaces */

        QWidget#conversionSection,
        QWidget#downloadSection {{
            background-color: {Colors.SURFACE};
            border: 1px solid {Colors.BORDER};
            border-radius: {Radius.PANEL}px;
        }}

        QScrollArea#convertScrollArea,
        QScrollArea#downloadScrollArea {{
            border: none;
            background-color: transparent;
        }}

        QLabel#downloadExtractionStatus[error="true"] {{
            color: {Colors.ERROR};
        }}
    """


def apply_styles(application: QApplication) -> None:
    application.setStyle("Fusion")

    font = QFont(Typography.FAMILY)
    font.setPixelSize(Typography.BODY)

    application.setFont(font)
    application.setPalette(create_palette())
    application.setStyleSheet(create_stylesheet())