import json
import subprocess
import sys
import re
import os

WEBHOOK_URL = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=b1acee95-869e-4428-95ec-104e46daa7c1"
REPO_URL = "https://github.com/n8n-io/n8n.git"
REMOTE_NAME = "official"

def run_command(command):
    try:
        result = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        print(f"Error running command {' '.join(command)}: {e.stderr}")
        return None

def setup_git():
    remotes = run_command(["git", "remote"])
    if REMOTE_NAME not in remotes.split():
        print(f"Adding remote {REMOTE_NAME}...")
        run_command(["git", "remote", "add", REMOTE_NAME, REPO_URL])

    print("Fetching updates...")
    run_command(["git", "fetch", REMOTE_NAME, "--tags"])

def get_local_version():
    try:
        with open("package.json", "r") as f:
            data = json.load(f)
            return data.get("version")
    except FileNotFoundError:
        print("package.json not found.")
        return None

def get_latest_remote_version():
    tags_output = run_command(["git", "tag", "--list", "n8n@*"])
    if not tags_output:
        return None

    tags = tags_output.split('\n')
    versions = []
    for tag in tags:
        # tag format: n8n@2.4.0
        match = re.match(r"n8n@(\d+\.\d+\.\d+)", tag)
        if match:
            versions.append(match.group(1))

    if not versions:
        return None

    # Sort versions
    versions.sort(key=lambda s: list(map(int, s.split('.'))))
    return versions[-1]

def parse_changelog(version):
    # Try to get CHANGELOG.md from the specific tag
    # The tag is n8n@{version}
    tag_ref = f"n8n@{version}"

    print(f"Reading CHANGELOG.md from {tag_ref}...")
    content = run_command(["git", "show", f"{tag_ref}:CHANGELOG.md"])

    if not content:
        # Fallback to master if tag doesn't have the file (unlikely)
        print("Fallback to master for CHANGELOG...")
        content = run_command(["git", "show", f"{REMOTE_NAME}/master:CHANGELOG.md"])
        if not content:
            return "Unable to retrieve changelog."

    lines = content.split('\n')
    extracted_lines = []
    capture = False

    # Changelog format usually:
    # # [2.4.0](...) (date)
    # or
    # ## [2.4.0]...

    version_header_pattern = re.compile(rf"^#+\s+\[?{re.escape(version)}\]?")

    for line in lines:
        if version_header_pattern.match(line):
            capture = True
            extracted_lines.append(line)
            continue

        if capture:
            # Stop if we hit the next version header (starts with # [digit or # digit)
            if re.match(r"^#+\s+\[?\d+\.\d+\.\d+", line):
                break
            extracted_lines.append(line)

    return "\n".join(extracted_lines).strip()

def send_notification(version, changelog_summary):
    content = f"n8n New Version Detected: {version}\n\n{changelog_summary}"
    # Truncate if too long (WeChat usually has limits, safely say 4000 chars)
    if len(content) > 2000:
         content = content[:2000] + "\n...(truncated)"

    payload = {
        "msgtype": "text",
        "text": {
            "content": content
        }
    }

    curl_command = [
        "curl", WEBHOOK_URL,
        "-H", "Content-Type: application/json",
        "-d", json.dumps(payload)
    ]

    print("Sending webhook notification...")
    result = run_command(curl_command)
    print("Notification sent.")

def main():
    print("Starting update check...")
    setup_git()

    local_version = get_local_version()
    print(f"Local version: {local_version}")

    remote_version = get_latest_remote_version()
    print(f"Latest remote version: {remote_version}")

    if not local_version or not remote_version:
        print("Could not determine versions.")
        return

    # Compare versions
    local_parts = list(map(int, local_version.split('.')))
    remote_parts = list(map(int, remote_version.split('.')))

    if remote_parts > local_parts:
        print(f"New version available: {remote_version}")
        changelog = parse_changelog(remote_version)
        send_notification(remote_version, changelog)
    else:
        print("No new version detected.")

if __name__ == "__main__":
    main()
