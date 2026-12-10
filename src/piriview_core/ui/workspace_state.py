"""Full v360 UID-keyed collage settings, adapted to the Core service boundary."""
import json


class WorkspaceState:
    def save_collage_splitter_sizes(self):
        count = self.controller.visible_count
        if count > 1:
            sizes = [splitter.sizes() for splitter in self.collage_splitters]
            self.app_settings.setValue(f'ui/collage/splitter_sizes_{count}', json.dumps(sizes))

    def restore_collage_splitter_sizes(self, count):
        try:
            sizes = json.loads(str(self.app_settings.value(f'ui/collage/splitter_sizes_{count}', '[]')))
            for splitter, values in zip(self.collage_splitters, sizes):
                if isinstance(values, list) and len(values) == splitter.count() and all(int(v) >= 0 for v in values) and sum(values) > 0:
                    splitter.setSizes([int(v) for v in values])
        except (ValueError, TypeError):
            pass

    def save_collage_workspace_state(self):
        self.save_collage_splitter_sizes()
        self.app_settings.setValue('ui/collage/enabled', self.viewport_collage_button.isChecked())
        self.app_settings.setValue('ui/collage/layout_count', self.viewport_layout_combo.currentData())
        if not self.controller.repository.series:
            return
        contexts = []
        for cell in range(self.controller.navigation.cell_count):
            context = self.controller.navigation.context(cell)
            if context is not None:
                context['series_uid'] = self.controller.repository.uid(context.pop('series_index'))
            contexts.append(context)
        self.app_settings.setValue('ui/collage/contexts', json.dumps(contexts))
        self.app_settings.setValue('ui/collage/active_index', self.controller.active_cell_id())

    def restore_collage_workspace_state(self):
        """Restore only after the user opens matching series; never reopen paths."""
        try:
            contexts = json.loads(str(self.app_settings.value('ui/collage/contexts', '[]')))
            if not isinstance(contexts, list):
                return False
            uid_to_index = {uid: index for index, uid in enumerate(self.controller.repository.series)}
            if not any(isinstance(c, dict) and c.get('series_uid') in uid_to_index for c in contexts):
                return False
            for cell, context in enumerate(contexts[:self.controller.navigation.cell_count]):
                if not isinstance(context, dict) or context.get('series_uid') not in uid_to_index:
                    self.controller.navigation.clear_cell(cell)
                    continue
                context = dict(context)
                context['series_index'] = uid_to_index[context.pop('series_uid')]
                self.controller.navigation.import_context(cell, context, 'workspace restore')
                state = self.controller.navigation.state(cell)
                self.controller.navigation.set_slice(cell, max(0, min(state.slice_index, self.controller.count(cell)-1)))
            active = int(self.app_settings.value('ui/collage/active_index', 0))
            self.controller.navigation.select_cell(max(0, min(active, self.controller.visible_count-1)))
            self.restore_collage_splitter_sizes(self.controller.visible_count)
            self.controller.emit()
            return True
        except (ValueError, TypeError, KeyError, IndexError, RuntimeError) as error:
            self.statusBar().showMessage(f'Saved viewing state could not be restored: {error}', 8000)
            return False
