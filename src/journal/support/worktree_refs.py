TIPS_REF = "refs/journal/worktrees"
# Where each worker branch last stood on the branch it merges into, keyed by branch name.
BASES_REF = "refs/journal/worker-bases"
# The unsaved work of a removed worker worktree, one commit per repository on top of its HEAD, keyed by the worktree's folder name.
SAVED_REF = "refs/journal/saved"
# The tip each worker branch clocked out with, keyed by branch name.
DELIVERED_REF = "refs/journal/delivered"
