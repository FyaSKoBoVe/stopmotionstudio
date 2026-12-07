"""In-memory undo and redo history for project sequences."""

from copy import deepcopy


class ProjectHistory:
    def __init__(self, limit: int = 100) -> None:
        self.limit = limit
        self.undo_stack: list[object] = []
        self.redo_stack: list[object] = []

    def push(self, state: object) -> None:
        self.undo_stack.append(deepcopy(state))
        if len(self.undo_stack) > self.limit:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def undo(self, current_state: object) -> object | None:
        if not self.undo_stack:
            return None
        self.redo_stack.append(deepcopy(current_state))
        return deepcopy(self.undo_stack.pop())

    def redo(self, current_state: object) -> object | None:
        if not self.redo_stack:
            return None
        self.undo_stack.append(deepcopy(current_state))
        return deepcopy(self.redo_stack.pop())

    def clear(self) -> None:
        self.undo_stack.clear()
        self.redo_stack.clear()
