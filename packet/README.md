# SUGAR39 proposed hosted measurement, not run

Target: sugarlabs/finance-activity pull request 39, read again on 2027-01-02 at 10:58Z (open, same commits).

| name here | commit |
| --- | --- |
| base | 17800f571069fffd2ff8995ec1a2fa7bc008c066 |
| oldhead | 3fd020e7ccc610dba9aa5cb1f8c797ef468ea84c |
| head | 3e35f749128f84fc7d7d1e7b3ba732016912c215 |

Question: what does the real Finance activity do with amounts typed into its register, and which value comes back after save, close and reopen? kit/sources/SOURCES.json names the source and the sha256 of every project file. Project files keep their own licence (COPYING is included). The scripts here are GPL-3.0-or-later.

## Launch

Only the separately approved route launches it. packet/ goes to the branch root. packet/workflow.yml goes unchanged to .github/workflows/hostrow-sugar39.yml, on branch hostrow-sugar39-20270102. Add the files with `git add -f`, because an ignore rule of the receiving repository could drop one. verify.py stops a job when a file is missing, extra or different. One push, one attempt, no retry.

## Jobs

| job | runner | limit | what |
| --- | --- | --- | --- |
| gui-debian | ubuntu-24.04 | 50 min | the real activity in a Debian trixie container, Python 3.13, Sugar 0.121 |
| gui-fedora | ubuntu-24.04 | 50 min | the same in a Fedora 44 container, Python 3.14, Sugar 0.121 |
| table, 6 jobs | ubuntu-24.04, macos-15, windows-2025, each with Python 3.13 and 3.14 | 10 min | the evaluator alone, with stand-ins for the Sugar imports |

Each gui job runs nine sessions, one after the other:

- one session of our own stand-in activity, which shows that the reading channels work (saved value, message, exception);
- base, oldhead and head in en_US, two repeats each: `20+5`, `True`, `True+2`, `False`, `12.50`, `abc`;
- head in de_DE, two repeats: `20+5`, `12.50`, `12,50`, `True`.

Controls in summary.json: standin_channels_work, oldhead_true_becomes_1, head_plain_number_saved, repeats_equal, sessions_complete. If oldhead does not show the known fault (`True` becomes 1), that setup does not count. The controls give no verdict on the pull request.

## Limits

- Token: contents read only. No secrets. Synthetic data only. Quota only, no spend.
- Network: image build and the setup steps only. The image build stops after 1080 s. The sessions run in a container without network.
- Container: uid 1000, read-only root, no capabilities, no-new-privileges, 2 CPUs, 3 GB memory without swap, 512 processes, 768 MB /tmp. Only out/box is writable on the host.
- Time: preflight 60 s, each session 240 s, all sessions 1500 s.
- Output: 83886080 B per gui job, checked once a second, so a short overshoot is possible.
- System call filter: Docker's default. If, and only if, the preflight (two images, two locales) fails under it, the same preflight and the sessions run once with seccomp=unconfined. out/status.txt names the one used.
- Base images are pinned by digest. Distribution packages are not pinned; packages.txt lists what was installed.

## Stops

Wrong sums, failed build, failed preflight under both filters, a session over its time, output cap. Each is inconclusive and says nothing about the project.

## Checked before the request

Syntax of every script, and the driver, runner, entry and wrap scripts on our stand-in activity in a local box without Docker. Revision 2 changes one line of kit/image/check-image.sh and this paragraph. mac-cli:gc-contrib ran host.sh of revision 1 in a throwaway container as preparation: on both systems the packages installed, then the image check stopped, because it did not read `Exec = ` written with spaces. The workflow has not been run.
