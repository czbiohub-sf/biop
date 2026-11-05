import sys

from PyQt5.QtWidgets import (
    QMessageBox,
    QApplication,
    QWidget,
    QPushButton,
)


class Popup(QMessageBox):
    """Popup message box for user info, warnings, etc. in GUI."""

    Yes = QMessageBox.Yes
    No = QMessageBox.No

    def __init__(self, title: str, text: str, err: bool = False, yn: bool = False):
        """Create message box.

        Args:
            title: Window title
            text:  Window message
            err:   If True, use 'Warning' icon
                   If False, use 'Information' icon
            yn:    If True, include 'Yes' and 'No' buttons
                   If False, include 'Ok' button only
        """
        super().__init__()
        if err:
            self.setIcon(QMessageBox.Warning)
        else:
            self.setIcon(QMessageBox.Information)
        self.setWindowTitle(title)
        self.setText(text)
        if yn:
            self.setStandardButtons(QMessageBox.No | QMessageBox.Yes)
        else:
            self.setStandardButtons(QMessageBox.Ok)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = QWidget()

    def show():
        box = Popup("Test", "hiii")
        out = box.exec()
        print(out)

    button = QPushButton(win)
    button.setText("TEST")
    button.move(50, 50)
    button.clicked.connect(show)

    win.show()
    sys.exit(app.exec_())
