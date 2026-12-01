from rebuttalflow.controller.project import Project


class WorkspaceTools:
    def __init__(self, project: Project, dry_run: bool = False):
        self.project = project
        self.dry_run = dry_run
