"""Тёмная тема, общая для окон программы."""
STYLE = """
QWidget { background: #0A0A0A; color: #E0E0E0; font-size: 14px; }
QLabel, QCheckBox { background: transparent; }
#panel { background: #141414; }
QLabel#status { font-weight: bold; padding: 4px 0; }
QLabel#status[error="true"] { color: #E53935; }
QLabel[class="caption"] { color: #BDBDBD; }
QPushButton { background: #1E1E1E; border: 0; border-radius: 10px; padding: 8px 12px; }
QPushButton:hover { background: #2A2A2A; }
QPushButton#start { background: #43A047; color: white; font-size: 26px; font-weight: bold; border-radius: 16px; }
QPushButton#start[running="true"] { background: #E53935; }
QPushButton#start:disabled { background: #2E4A2F; color: #8A8A8A; }
QPushButton#reset { font-size: 16px; font-weight: bold; border-radius: 16px; }
QPushButton[class="opt"] { background: transparent; border: 1.5px solid #FFEB3B; color: #FFEB3B; border-radius: 9px; padding: 5px 10px; }
QPushButton[class="opt"]:checked { background: #FFEB3B; color: #000; font-weight: 600; }
QPushButton[class="opt"]:disabled { border-color: #555; color: #555; }
QTextEdit { background: #000; border: 1px solid #1E1E1E; border-radius: 8px; padding: 6px; font-size: 17px; }
QComboBox { background: #1E1E1E; border: 1px solid #333; border-radius: 8px; padding: 6px 8px; }
QComboBox QAbstractItemView { background: #1E1E1E; selection-background-color: #FFEB3B; selection-color: #000; }
QSlider::groove:horizontal { height: 4px; background: rgba(255,255,255,0.3); border-radius: 2px; }
QSlider::sub-page:horizontal { background: #FFEB3B; border-radius: 2px; }
QSlider::handle:horizontal { background: #FFEB3B; width: 18px; height: 18px; margin: -7px 0; border-radius: 9px; }
QCheckBox::indicator { width: 18px; height: 18px; }
QProgressBar { background: #1E1E1E; border: 0; border-radius: 6px; height: 14px; text-align: center; color: #000; }
QProgressBar::chunk { background: #FFEB3B; border-radius: 6px; }
QLabel#debug_text { color: #9f9; font-family: Consolas; font-size: 12px; }
"""
