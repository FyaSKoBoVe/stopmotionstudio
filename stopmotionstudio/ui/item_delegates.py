from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtWidgets import QStyle, QStyleOptionViewItem, QStyledItemDelegate


class InsetSelectionDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index) -> None:
        if not option.state & QStyle.State_Selected:
            super().paint(painter, option, index)
            return

        unselected_option = QStyleOptionViewItem(option)
        unselected_option.state &= ~(QStyle.State_Selected | QStyle.State_HasFocus)
        super().paint(painter, unselected_option, index)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        pen = painter.pen()
        pen.setColor(option.palette.color(QPalette.Highlight))
        pen.setWidth(2)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(option.rect.adjusted(3, 3, -4, -4), 4, 4)
        painter.restore()
