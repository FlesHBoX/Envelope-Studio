"""Qt popup completion for library categories and comma-separated tags."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCompleter
from .completion import complete_tag, tag_prefix


class TagCompleter(QCompleter):
    def splitPath(self, path):
        return [tag_prefix(path)]

    def pathFromIndex(self, index):
        return complete_tag(self.widget().text(), super().pathFromIndex(index))


def attach_completion(edit, values, tags=False):
    cls = TagCompleter if tags else QCompleter
    completer = cls(values, edit)
    completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    completer.setFilterMode(Qt.MatchFlag.MatchContains)
    completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
    edit.setCompleter(completer)
    return completer
