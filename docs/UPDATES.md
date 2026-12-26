# Publishing Windows updates

The update feed is the public GitHub Releases page for itsmfz/pulse-studio. Commits and tags alone do not trigger an update. Only the latest 30 release entries are considered. The app selects the highest compatible version with both required assets. An offline check leaves the current installation usable.

1. Set VERSION in Pulse/updates.py, the visible setup version in Pulse/Setup.cs and the npm package version. Use numeric versions such as 2.1.0 or 2.1.0-beta.3. Always increment the version.
2. Build the host and UI and run the test suites described in the README. Build the Windows installer with Python 3.10 and build.py. Require Authenticode signing for commercial releases. Set PULSE_REQUIRE_SIGNING=1 and PULSE_SIGNING_THUMBPRINT before building them.
3. On the original publishing Windows account, sign the final installer for the Pulse updater. Use PowerShell with the exact filename from the build. The following illustrates the current beta.

```powershell
./sign-update.ps1 -Installer ./dist/Pulse-Setup-2.1.0-beta.2-unsigned.exe
```

4. Publish a GitHub release with a matching tag, for example v2.1.0-beta.2. Mark beta tags as prereleases. Attach the installer and its matching .exe.sig without renaming either. The .sha256 file is optional. Never publish credentials or a private key. Test the release from an older copy using a disposable session before wider distribution.

The updater accepts Pulse-Setup-VERSION.exe or Pulse-Setup-VERSION-unsigned.exe, in that order. Both require a valid 384-byte detached signature over the exact file name and installer digest. The unsigned suffix means Windows Authenticode is absent. The Pulse update signature is separate. Editing the installer after signing invalidates it.

Pulse/UpdatePublic.xml is the public verification key embedded at build time. The matching non-exportable signing key lives in the publisher's Windows user key store under Pulse Studio Windows release signing v1. The initialization step was already completed. Do not reinitialize it or replace the public key for routine releases. To move to a different signing account, distribute a transition build containing the new public key while signing that installer with the old key. Losing the original account or key first will require a manually installed trusted build.

For a recovery after a failed restart, close Pulse and preserve the Session folder and portable.flag. Restore the three program components together from the same .pulse-previous-* directory. The helper attempts automatic rollback on file replacement or launch errors. A crash after Windows starts the new process requires a manual recovery.
