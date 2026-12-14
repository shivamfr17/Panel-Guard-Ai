APP_STYLE = """
QMainWindow, QWidget#root { background: #F4F7FA; color: #1D2B3A; }
QWidget { font-family: "Segoe UI"; font-size: 10pt; }
QFrame#sidebar { background: #142B43; border: none; }
QLabel#brand { color: #FFFFFF; font-size: 16pt; font-weight: 750; padding: 5px 4px 2px 4px; }
QLabel#brandSubtitle { color: #AFC1D2; font-size: 8pt; letter-spacing: 1px; padding: 0 4px 18px 4px; }
QLabel#navSection { color: #91A8BC; font-size: 8pt; font-weight: 700; padding: 18px 8px 5px 8px; }
QPushButton#navButton { background: transparent; color: #D7E2EC; border: 0; border-radius: 7px; text-align: left; padding: 11px 12px; font-weight: 550; }
QPushButton#navButton:hover { background: #203B57; color: #FFFFFF; }
QPushButton#navButton:checked { background: #285477; color: #FFFFFF; font-weight: 700; }
QLabel#sidebarFooter { color: #AFC1D2; font-size: 8pt; padding: 12px 5px; border-top: 1px solid #2A435C; }
QLabel#pageTitle { color: #172B45; font-size: 22pt; font-weight: 700; }
QLabel#pageSubtitle { color: #68798A; font-size: 10pt; }
QLabel#sectionTitle { color: #20364B; font-size: 12pt; font-weight: 700; }
QLabel#muted { color: #68798A; }
QLabel#stepNumber { color: #FFFFFF; background: #2B6590; border-radius: 12px; min-width: 24px; max-width: 24px; min-height: 24px; max-height: 24px; qproperty-alignment: AlignCenter; font-weight: 700; }
QFrame#card, QFrame#metricCard { background: #FFFFFF; border: 1px solid #DDE5EC; border-radius: 10px; }
QFrame#stepCard { background: #FFFFFF; border: 1px solid #DDE5EC; border-radius: 8px; }
QFrame#stepCard[complete="true"] { border: 1px solid #6DA78B; background: #F2FAF5; }
QFrame#runtimeCard { background: #FFFFFF; border: 1px solid #DDE5EC; border-radius: 9px; }
QLabel#metricValue { color: #173B5B; font-size: 24pt; font-weight: 750; }
QLabel#metricLabel { color: #64778A; font-size: 8pt; font-weight: 700; }
QPushButton { background: #EAF0F5; color: #25435D; border: 1px solid #D5E0E9; border-radius: 7px; padding: 9px 12px; font-weight: 650; }
QPushButton:hover { background: #DCE8F1; }
QPushButton:disabled { background: #F0F3F6; color: #9AA8B5; border-color: #E3E8ED; }
QPushButton#primaryButton { background: #1E5D8C; color: #FFFFFF; border: 1px solid #1E5D8C; }
QPushButton#primaryButton:hover { background: #174B73; }
QPushButton#secondaryButton { background: #FFFFFF; color: #244B69; border: 1px solid #B9CBD9; }
QPushButton#secondaryButton:hover { background: #EFF5F9; }
QPushButton#quietButton { background: transparent; color: #2D5E82; border: 0; padding-left: 3px; text-align: left; }
QListWidget, QTableWidget, QTextEdit, QTableView { background: #FFFFFF; border: 1px solid #DDE5EC; border-radius: 7px; color: #26394B; selection-background-color: #DDEBF6; selection-color: #173B5B; }
QListWidget { padding: 5px; }
QListWidget::item { padding: 8px; border-radius: 5px; }
QHeaderView::section { background: #EEF3F7; color: #566B7E; border: 0; border-bottom: 1px solid #DDE5EC; padding: 8px; font-weight: 700; }
QTabWidget::pane { border: 1px solid #DDE5EC; border-radius: 8px; background: #FFFFFF; }
QTabBar::tab { background: #EAF0F5; color: #4B6276; padding: 9px 15px; margin-right: 4px; border-top-left-radius: 6px; border-top-right-radius: 6px; }
QTabBar::tab:selected { background: #FFFFFF; color: #1E5279; font-weight: 700; }
QLabel#statusBarLabel { color: #5D7082; background: #FFFFFF; border-top: 1px solid #DDE5EC; padding: 7px 10px; }
QLabel#hintBox { background: #EEF5FA; color: #47647D; border: 1px solid #D5E4EE; border-radius: 7px; padding: 9px 11px; }
QLabel#successText { color: #23754A; font-weight: 700; }
QLabel#warningText { color: #9A6818; font-weight: 700; }
QLabel#dangerText { color: #A33B35; font-weight: 700; }
QScrollArea { border: 0; background: transparent; }
""";
