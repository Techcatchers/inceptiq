"""``-m live`` only: a real personal access token lists a repo, and git reads its
head with the token in the header (ADR 0019 task 0 and §9). Never in CI. Skipped
without:

- ``IQ_TEST_ADO_ORG``: the organization (``kestrel-co``);
- ``IQ_TEST_ADO_PAT``: a PAT on it with Code (Read);
- ``IQ_TEST_ADO_REPO``: the repo's ref, ``<org>/<project>/<repo>``, as in
  ``kestrel-co/Order To Cash/Order To Cash``.

GET and ``git ls-remote`` only. The PAT reaches git through ``GIT_CONFIG_*``, never the
argv, and nothing read is printed: a failure names refs and counts.
"""

import asyncio
import os
import shutil
import subprocess

import pytest
from iq_azure_devops import plugin
from pydantic import SecretStr

pytestmark = [pytest.mark.live, pytest.mark.anyio]
ORG = os.environ.get("IQ_TEST_ADO_ORG")
PAT = os.environ.get("IQ_TEST_ADO_PAT")
REPO = os.environ.get("IQ_TEST_ADO_REPO")
NEEDED = pytest.mark.skipif(
    not (ORG and PAT and REPO), reason="no live Azure DevOps PAT or repo"
)


@NEEDED
async def test_the_pat_lists_the_repo_and_git_reads_its_head() -> None:
    assert ORG is not None
    assert PAT is not None
    assert REPO is not None
    connection = await plugin.connect(
        {"client_id": "00000000-0000-4000-8000-000000000000", "organization": ORG},
        {"client_secret": SecretStr("unused"), "pat": SecretStr(PAT)},
    )
    try:
        assert (await connection.health()).ok
        assert REPO in [r.ref for r in await connection.resources()]
        found = await connection.checkout(REPO)
    finally:
        await connection.aclose()
    git = shutil.which("git")
    assert git is not None
    env = {
        "PATH": os.environ.get("PATH", ""),
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "http.https://dev.azure.com/.extraHeader",
        "GIT_CONFIG_VALUE_0": found.auth_header.get_secret_value(),
    }
    listed = await asyncio.to_thread(
        subprocess.run,
        [git, "-c", "http.followRedirects=false", "ls-remote", found.clone_url, "HEAD"],
        env=env,
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert listed.returncode == 0, "git ls-remote was refused"
    assert listed.stdout.split()[0].decode() == found.sha
