"""Application chrome palette; envelope and artwork previews remain white."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor,QPalette
from PySide6.QtWidgets import QApplication

def apply_theme(mode):
    app=QApplication.instance()
    dark=mode=='dark' or (mode=='system' and app.styleHints().colorScheme()==Qt.ColorScheme.Dark)
    app.setStyle('Fusion')
    pal=QPalette()
    colors=({'Window':'#282b30','WindowText':'#e8e9ed','Base':'#1d2024','AlternateBase':'#30343a','Text':'#e8e9ed','Button':'#34383f','ButtonText':'#e8e9ed','ToolTipBase':'#34383f','ToolTipText':'#f4f4f4','Highlight':'#346eb0','HighlightedText':'#ffffff','Link':'#8ebfff','LinkVisited':'#c0a4ff','Light':'#53575f','Midlight':'#42464e','Mid':'#353942','Dark':'#16191d','Shadow':'#111315','PlaceholderText':'#969ba4'} if dark else {'Window':'#f0f1f3','WindowText':'#22252a','Base':'#ffffff','AlternateBase':'#e9ebee','Text':'#22252a','Button':'#f0f1f3','ButtonText':'#22252a','ToolTipBase':'#ffffe5','ToolTipText':'#22252a','Highlight':'#2669ad','HighlightedText':'#ffffff','Link':'#145ca5','LinkVisited':'#70439b','Light':'#ffffff','Midlight':'#e2e5ea','Mid':'#b9bec7','Dark':'#8b919b','Shadow':'#646a74','PlaceholderText':'#777d87'})
    for name,color in colors.items():pal.setColor(getattr(QPalette.ColorRole,name),QColor(color))
    for role in ('WindowText','Text','ButtonText','PlaceholderText'):
        pal.setColor(QPalette.ColorGroup.Disabled,getattr(QPalette.ColorRole,role),QColor('#81858d' if dark else '#a1a3a8'))
    app.setPalette(pal)
    return dark
