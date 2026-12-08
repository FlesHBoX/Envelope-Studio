"""Qt undo commands for complete document transactions."""
import time
from PySide6.QtGui import QUndoCommand

class EditCommand(QUndoCommand):
    def __init__(self,window,before,after,old_selection,new_selection,label,merge_key=None):
        super().__init__(label)
        self.window=window; self.before=before; self.after=after
        self.old_selection=old_selection; self.new_selection=new_selection
        self.merge_key=merge_key; self.when=time.monotonic(); self.first=True
    def redo(self):
        if self.first:self.first=False; return
        self.window.restore_edit(self.after,self.new_selection)
    def undo(self):self.window.restore_edit(self.before,self.old_selection)
    def id(self):return 1 if self.merge_key is not None else -1
    def mergeWith(self,other):
        if not isinstance(other,EditCommand) or self.merge_key!=other.merge_key or other.when-self.when>0.75:return False
        self.after=other.after; self.new_selection=other.new_selection; self.when=other.when
        return True
