# Linux privilege escalation (authorized hosts only)

Goal: understand a host you own or are authorized to assess, then recommend
hardening. Do not use these steps on systems you do not control.

## Enumeration
- Identity: `id`, `sudo -l`, `groups`, `whoami`
- Users/sessions: `who`, `w`, `last`, `cat /etc/passwd`
- System: `uname -a`, `cat /etc/os-release`, `hostname`, `env`
- SUID/SGID: `find / -perm -4000 -type f 2>/dev/null`
- Writable paths: `find / -writable -type d 2>/dev/null`
- Capabilities: `getcap -r / 2>/dev/null`
- Cron: `crontab -l`, `ls -la /etc/cron*`, watch for writable scripts
- Services: `systemctl list-units --type=service`, socket files
- Scheduled/systemd timers and writable unit files.

## Common misconfigurations to look for
- Passwordless sudo for dangerous binaries (GTFOBins-style; authorized only).
- Writable service binaries or units running as root.
- Weak file permissions on `/etc/passwd`, private keys, backups.
- Secrets in environment variables, history files, config files.
- Kernel version with known local privilege escalation (validate, don't exploit
  in production).
- Mounted shares or containers with excessive privileges.

## Containers
- Check `/proc/1/cgroup`, mounted docker socket, capabilities.
- Running as root inside a container is not host root; verify isolation.

## Remediation
- Least privilege, restrict sudo, fix permissions, patch, remove unused SUID.
- Centralise logging and monitor privilege changes.
