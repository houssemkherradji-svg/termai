# Reconnaissance (authorized engagements only)

Rule zero: confirm written scope and authorization before any active probing.

## 1. Passive recon
- WHOIS / RDAP: `whois example.com`, `rdap example.com`
- DNS: `dig`, `dnsx`, `amass enum -passive -d example.com`
- Certificate transparency: `crt.sh`, `curl 'https://crt.sh/?q=%25.example.com&output=json'`
- Search engines / archives: Google dorks, `web.archive.org`, `gau`, `waybackurls`
- Code & leaks: GitHub search, `trufflehog`, `gitleaks` (only on your own org)
- Shodan / Censys / FOFA for exposed services on in-scope IP ranges.

## 2. Subdomain / asset discovery
- `subfinder -d example.com -silent`
- `amass enum -active -d example.com`
- `assetfinder --subs-only example.com`
- Resolve and probe: `dnsx`, `httpx -title -tech-detect -status-code`

## 3. Port / service scanning (in scope)
- `nmap -sT -sV -p- --min-rate 1000 <target>` (authorized, avoid `-T4` on fragile hosts)
- UDP for common services: `nmap -sU --top-ports 50 <target>`
- Service scripts only when safe: `nmap -sV --script=banner <target>`

## 4. Content discovery
- `ffuf -u https://target/FUZZ -w wordlist.txt -mc 200,204,301,302,403`
- `gobuster dir -u https://target -w wordlist.txt`
- Check `robots.txt`, `sitemap.xml`, `.well-known/`, common backups/`/.git/`.

## 5. Output hygiene
- Save raw output per tool and timestamp it.
- Track scope, targets, and findings in a notes file or your report template.
- Prefer low-noise requests; respect rate limits in the rules of engagement.
