"""Run post-selection interventions through the unchanged, frozen batch runner."""
import fcntl
from batch import execute, jobs, LAB, require

if __name__ == "__main__":
    lock = (LAB / "batch.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    require((LAB / "results/series/complete").is_file(), "finish series first")
    for name,cases,arms in (
        ("horizon", ("t002808","t002844","t002854"), ("pinned-before","pinned-after")),
        ("cross", ("h04","h06","h11"), ("released-plain-generic","released-plain-custom",
                                      "released-include-generic","released-include-custom"))):
        execute(name, jobs(cases,arms,("project","seen"),2,2821),name)
