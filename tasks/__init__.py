"""Project tasks, run with invoke: `uv run inv --list`."""

from invoke.collection import Collection

from tasks import deploy, discord, droplet, github, observe, release

ns = Collection(github, droplet, deploy, discord, release)
ns.add_task(observe.logs_task)
ns.add_task(observe.status_task)
ns.add_task(observe.smoke_task)
