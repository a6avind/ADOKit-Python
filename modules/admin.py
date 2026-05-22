from modules.core import get_auth_headers, rate_limiter
from modules.display import DisplayManager
import requests
import re


def _get_tokens_json(client, query: str):
    match = re.search(r"dev.azure.com/([^/]+)", getattr(client, "org_url", ""))
    if not match:
        print("[-] ERROR: Could not extract organization name from URL")
        return None
    base = f"https://vssps.dev.azure.com/{match.group(1)}"
    url = f"{base}/_apis/Token/SessionTokens{query}"
    headers = get_auth_headers(pat_token=getattr(client, "pat_token", None))
    if hasattr(client, "request"):
        resp = client.request("GET", url, headers=headers)
    else:
        resp = rate_limiter.with_retry(requests.get)(url, headers=headers, timeout=30)
    if resp.status_code != 200:
        print(f"[-] INFO: Status {resp.status_code}: {resp.text[:200]}")
        return None
    try:
        return resp.json() or {}
    except Exception:
        return {}


class Admin:
    def __init__(self, client):
        self.client = client

    def add_user(self, user: str, license_type: str = "express", **kwargs):
        if not user:
            print("[-] ERROR: User is required")
            return
        print("\n[*] INFO: Add User")
        print(f"[*] INFO: User: {user}")
        try:
            user_descriptor = self.client.get_user_descriptor(user)
            if not user_descriptor:
                print(f"[-] ERROR: Could not find user '{user}'")
                return
            self._add_user_to_org(user, license_type, **kwargs)
        except Exception as e:
            print(f"[-] ERROR: {e}")

    def add_build_admin(self, user: str, project: str):
        if not user:
            print("[-] ERROR: User is required")
            return
        print("\n[*] INFO: Add Build Admin")
        print(f"[*] INFO: User: {user}")
        print(f"[*] INFO: Project: {project}")
        try:
            user_descriptor = self.client.get_user_descriptor(user)
            if not user_descriptor:
                print(f"[-] ERROR: Could not find user '{user}'")
                return
            self._add_build_admin(user, project)
        except Exception as e:
            print(f"[-] ERROR: {e}")

    def add_project_admin(self, user: str, project: str):
        if not user:
            print("[-] ERROR: User is required")
            return
        print("\n[*] INFO: Add Project Admin")
        print(f"[*] INFO: User: {user}")
        print(f"[*] INFO: Project: {project}")
        try:
            user_descriptor = self.client.get_user_descriptor(user)
            if not user_descriptor:
                print(f"[-] ERROR: Could not find user '{user}'")
                return
            self._add_project_admin(user, project)
        except Exception as e:
            print(f"[-] ERROR: {e}")

    def add_collection_admin(self, user: str):
        if not user:
            print("[-] ERROR: User is required")
            return
        print("\n[*] INFO: Add Collection Admin")
        print(f"[*] INFO: User: {user}")
        try:
            user_descriptor = self.client.get_user_descriptor(user)
            if not user_descriptor:
                print(f"[-] ERROR: Could not find user '{user}'")
                return
            self._add_collection_admin(user)
        except Exception as e:
            print(f"[-] ERROR: {e}")

    def remove_build_admin(self, user: str, project: str):
        if not user:
            print("[-] ERROR: User is required")
            return
        print("\n[*] INFO: Remove Build Admin")
        print(f"[*] INFO: User: {user}")
        print(f"[*] INFO: Project: {project}")
        try:
            user_descriptor = self.client.get_user_descriptor(user)
            if not user_descriptor:
                print(f"[-] ERROR: Could not find user '{user}'")
                return
            self._remove_build_admin(user, project)
        except Exception as e:
            print(f"[-] ERROR: {e}")

    def remove_project_admin(self, user: str, project: str):
        if not user:
            print("[-] ERROR: User is required")
            return
        print("\n[*] INFO: Remove Project Admin")
        print(f"[*] INFO: User: {user}")
        print(f"[*] INFO: Project: {project}")
        try:
            user_descriptor = self.client.get_user_descriptor(user)
            if not user_descriptor:
                print(f"[-] ERROR: Could not find user '{user}'")
                return
            self._remove_project_admin(user, project)
        except Exception as e:
            print(f"[-] ERROR: {e}")

    def remove_collection_admin(self, user: str):
        if not user:
            print("[-] ERROR: User is required")
            return
        print("\n[*] INFO: Remove Collection Admin")
        print(f"[*] INFO: User: {user}")
        try:
            user_descriptor = self.client.get_user_descriptor(user)
            if not user_descriptor:
                print(f"[-] ERROR: Could not find user '{user}'")
                return
            self._remove_collection_admin(user)
        except Exception as e:
            print(f"[-] ERROR: {e}")

    def _add_user_to_org(self, user: str, license_type: str = "express", **kwargs):

        print(f"[*] Adding user {user} to organization...")

        result = self.client.add_user(user, license_type)
        if result:
            print(f"[+] SUCCESS: User {user} added to organization")

            import sys
            if "-y" in sys.argv or "--yes" in sys.argv:
                response = "y"
            else:
                response = input(
                    "\n[*] Do you want to add this user to Project Administrators groups across all projects? (y/n): "
                )
            if response.lower() == "y":
                self._add_to_all_project_administrators(user)

            return True
        else:
            print("[-] ERROR: Failed to add user to organization")
            return False

    def _add_build_admin(self, user: str, project: str):

        if not project:
            print("[-] ERROR: Project is required for build admin operations")
            return

        print(f"[*] Adding {user} to Build Administrators in {project}...")

        groups = self.client._list_groups(project=project)
        build_admin_group = None

        for group in groups:
            if "Build Administrators" in group.get("displayName", ""):
                build_admin_group = group
                break

        if not build_admin_group:
            print("[-] ERROR: Build Administrators group not found")
            return

        group_descriptor = build_admin_group.get("descriptor")
        user_descriptor = self.client.get_user_descriptor(user)

        result = self.client.add_group_membership(group_descriptor, user_descriptor)
        if result:
            print(f"[+] SUCCESS: Added {user} to Build Administrators in {project}")
        else:
            print(f"[-] ERROR: Failed to add {user} to Build Administrators")

    def _add_project_admin(self, user: str, project: str):

        if not project:
            print("[-] ERROR: Project is required for project admin operations")
            return

        print(f"[*] Adding {user} to Project Administrators in {project}...")

        project_admin_group = None

        for group in self.client._list_groups(project=project):
            if "Project Administrators" in group.get("displayName", ""):
                project_admin_group = group
                break

        if not project_admin_group:
            print("[-] ERROR: Project Administrators group not found")
            return

        group_descriptor = project_admin_group.get("descriptor")
        user_descriptor = self.client.get_user_descriptor(user)

        result = self.client.add_group_membership(group_descriptor, user_descriptor)
        if result:
            print(f"[+] SUCCESS: Added {user} to Project Administrators in {project}")
        else:
            print(f"[-] ERROR: Failed to add {user} to Project Administrators")

    def _add_collection_admin(self, user: str):

        print(f"[*] Adding {user} to Project Collection Administrators...")

        collection_admin_group = None

        for group in self.client._list_groups(project=None):
            if "Project Collection Administrators" in group.get("displayName", ""):
                collection_admin_group = group
                break

        if not collection_admin_group:
            print("[-] ERROR: Project Collection Administrators group not found")
            return

        group_descriptor = collection_admin_group.get("descriptor")
        user_descriptor = self.client.get_user_descriptor(user)

        result = self.client.add_group_membership(group_descriptor, user_descriptor)
        if result:
            print(f"[+] SUCCESS: Added {user} to Project Collection Administrators")
        else:
            print(
                f"[-] ERROR: Failed to add {user} to Project Collection Administrators"
            )

    def _remove_build_admin(self, user: str, project: str):

        if not project:
            print("[-] ERROR: Project is required for build admin operations")
            return

        print(f"[*] Removing {user} from Build Administrators in {project}...")

        build_admin_group = None

        for group in self.client._list_groups(project=project):
            if "Build Administrators" in group.get("displayName", ""):
                build_admin_group = group
                break

        if not build_admin_group:
            print("[-] ERROR: Build Administrators group not found")
            return

        group_descriptor = build_admin_group.get("descriptor")
        user_descriptor = self.client.get_user_descriptor(user)

        result = self.client.remove_group_membership(group_descriptor, user_descriptor)
        if result:
            print(f"[+] SUCCESS: Removed {user} from Build Administrators in {project}")
        else:
            print(f"[-] ERROR: Failed to remove {user} from Build Administrators")

    def _remove_project_admin(self, user: str, project: str):

        if not project:
            print("[-] ERROR: Project is required for project admin operations")
            return

        print(f"[*] Removing {user} from Project Administrators in {project}...")

        project_admin_group = None

        for group in self.client._list_groups(project=project):
            if "Project Administrators" in group.get("displayName", ""):
                project_admin_group = group
                break

        if not project_admin_group:
            print("[-] ERROR: Project Administrators group not found")
            return

        group_descriptor = project_admin_group.get("descriptor")
        user_descriptor = self.client.get_user_descriptor(user)

        result = self.client.remove_group_membership(group_descriptor, user_descriptor)
        if result:
            print(
                f"[+] SUCCESS: Removed {user} from Project Administrators in {project}"
            )
        else:
            print(f"[-] ERROR: Failed to remove {user} from Project Administrators")

    def _remove_collection_admin(self, user: str):

        print(f"[*] Removing {user} from Project Collection Administrators...")

        collection_admin_group = None

        for group in self.client._list_groups(project=None):
            if "Project Collection Administrators" in group.get("displayName", ""):
                collection_admin_group = group
                break

        if not collection_admin_group:
            print("[-] ERROR: Project Collection Administrators group not found")
            return

        group_descriptor = collection_admin_group.get("descriptor")
        user_descriptor = self.client.get_user_descriptor(user)

        result = self.client.remove_group_membership(group_descriptor, user_descriptor)
        if result:
            print(f"[+] SUCCESS: Removed {user} from Project Collection Administrators")
        else:
            print(
                f"[-] ERROR: Failed to remove {user} from Project Collection Administrators"
            )

    def _add_to_all_project_administrators(self, user: str):

        try:
            print(
                f"\n[*] Adding {user} to Project Administrators across all projects..."
            )

            if not self.client.get_user_descriptor(user):
                print(f"[-] ERROR: Could not find user descriptor for {user}")
                return False

            user_descriptor = self.client.get_user_descriptor(user)
            projects = self.client._list_projects()
            if not projects:
                print("[-] ERROR: Could not retrieve projects list")
                return False

            print(f"[*] Found {len(projects)} projects to process...")

            success_count = 0
            for project in projects:
                project_name = project.get("name", "")
                if not project_name:
                    continue

                try:
                    project_admin_group = None

                    for group in self.client._list_groups(project=project_name):
                        if "Project Administrators" in group.get("displayName", ""):
                            project_admin_group = group
                            break

                    if not project_admin_group:
                        print(
                            f"[-] Project Administrators group not found for project {project_name}, skipping"
                        )
                        continue

                    group_descriptor = project_admin_group.get("descriptor")
                    if not group_descriptor:
                        print(
                            f"[-] Could not get group descriptor for Project Administrators in {project_name}"
                        )
                        continue

                    result = self.client.add_group_membership(
                        group_descriptor, user_descriptor
                    )
                    if result:
                        print(
                            f"[+] SUCCESS: Added {user} to Project Administrators in {project_name}"
                        )
                        success_count += 1
                    else:
                        print(
                            f"[-] Failed to add {user} to Project Administrators in {project_name}"
                        )

                except Exception as e:
                    print(f"[-] ERROR processing project {project_name}: {e}")
                    continue

            print(
                f"\n[*] Summary: Successfully added {user} to Project Administrators in {success_count} projects"
            )
            return success_count > 0

        except Exception as e:
            print(f"[-] ERROR: Failed to add to all Project Administrators: {e}")
            return False


def _list_tokens(
    client, query: str, token_type: str, columns: list, title: str, user: str = None
):
    try:
        print(f"\n[*] INFO: Listing {title}")
        if user:
            print(f"[*] INFO: Target user: {user}")
            print(
                "[!] WARNING: The SessionTokens API only retrieves tokens for the current authenticated session.\n"
                "[!] It cannot retrieve tokens for other users."
            )

        data = _get_tokens_json(client, query)
        items = []
        for t in (data.get("value") or []) if isinstance(data, dict) else []:
            item = {
                f"{token_type}id": t.get("authorizationId", ""),
                "name": t.get("displayName", ""),
                "scope": t.get("scope", ""),
                "validuntil": (t.get("validTo", "") or "")[:10],
            }
            if token_type == "sshkey":
                public_data = t.get("publicData", "")
                item["fingerprint"] = (
                    ("..." + public_data[-20:])
                    if isinstance(public_data, str) and len(public_data) > 20
                    else public_data
                )
            items.append(item)

        if not items:
            print(f"[-] INFO: No {title} found")
            return

        DisplayManager.display_table(items, columns, title, max_width=50)
    except Exception as ex:
        print(f"\n[-] ERROR: {ex}")


def list_pats(client, user: str = None, **kwargs):
    _list_tokens(
        client,
        "?api-version=7.1-preview.1",
        "pat",
        ["PAT ID", "Name", "Scope", "Valid Until"],
        "Personal Access Tokens",
        user,
    )


def list_ssh_keys(client, user: str = None, **kwargs):
    _list_tokens(
        client,
        "?isPublic=true&includePublicData=true&api-version=7.1-preview.1",
        "sshkey",
        ["SSH Key ID", "Name", "Scope", "Valid Until", "Fingerprint"],
        "SSH Keys",
        user,
    )
