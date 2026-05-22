import json
import re
import requests
from modules.core import get_auth_headers, rate_limiter


class IAM:
    def __init__(self, client):
        self.client = client

    def _display_table(self, data: list, columns: list, title: str = ""):
        if not data:
            print(f"[-] INFO: No {title.lower()} found")
            return

        if title:
            print(f"\n[*] INFO: {title}")

        header = " | ".join(f"{col:<{max(20, len(col))}}" for col in columns)
        print(header + "\n" + "-" * len(header))

        for item in data:
            row_values = []
            for col in columns:
                value = ""
                if isinstance(item, dict):
                    if col in item:
                        value = str(item[col])
                    else:
                        col_lower = col.lower()
                        for k, v in item.items():
                            if k.lower() == col_lower:
                                value = str(v)
                                break
                        if not value:
                            col_snake = col_lower.replace(" ", "_")
                            for k, v in item.items():
                                if k.lower().replace(" ", "_") == col_snake:
                                    value = str(v)
                                    break
                        if not value:
                            col_clean = col_lower.replace(" ", "").replace("_", "")
                            for k, v in item.items():
                                k_clean = k.lower().replace(" ", "").replace("_", "")
                                if k_clean == col_clean:
                                    value = str(v)
                                    break
                if len(value) > 50:
                    value = value[:47] + "..."
                row_values.append(f"{value:<{max(20, len(col))}}")
            print(" | ".join(row_values))

    def list_users(self, search: str = ""):
        users = self.client._list_users()

        if not users:
            print("[-] INFO: No users found")
            return

        if search:
            search_lower = search.lower()
            users = [
                user
                for user in users
                if search_lower in (user.get("displayName", "") or "").lower()
                or search_lower in (user.get("principalName", "") or "").lower()
                or search_lower in (user.get("mailAddress", "") or "").lower()
            ]

            if not users:
                print(f"[-] INFO: No users found matching '{search}'")
                return

        normalized_users = [
            {
                "display_name": user.get("displayName", ""),
                "email": user.get("mailAddress", ""),
                "role": user.get("accessLevel", {}).get("displayName", ""),
            }
            for user in users
        ]

        self._display_table(
            normalized_users,
            ["Display Name", "Email", "Role"],
            f"Found {len(normalized_users)} users",
        )

    def list_groups(self, search: str, group: str):
        if group:
            self._get_members(group, "group")
        else:
            groups = self.client._list_groups(project=None)

            if not groups:
                print("[-] INFO: No groups found")
                return

            if search:
                search_lower = search.lower()
                groups = [
                    group_item
                    for group_item in groups
                    if search_lower in group_item.get("displayName", "").lower()
                    or search_lower in group_item.get("principalName", "").lower()
                ]

                if not groups:
                    print(f"[-] INFO: No groups found matching '{search}'")
                    return
                print(f"[+] INFO: Found {len(groups)} matching groups")
            else:
                print(f"[+] INFO: Found {len(groups)} groups")

            print(
                f"{'Display Name':<50} | {'Principal Name':<50} | {'Description':<50}\n"
                + "-" * 152
            )

            for group_item in groups:
                display_name = (
                    group_item.get("displayName", "")[:50]
                    if len(group_item.get("displayName", "")) > 50
                    else group_item.get("displayName", "")
                )
                principal_name = (
                    group_item.get("principalName", "")[:50]
                    if len(group_item.get("principalName", "")) > 50
                    else group_item.get("principalName", "")
                )
                description = (
                    group_item.get("description", "")[:50]
                    if len(group_item.get("description", "")) > 50
                    else group_item.get("description", "")
                )
                print(f"{display_name:<50} | {principal_name:<50} | {description:<50}")

    def list_teams(self, project: str, search: str, group: str):

        if group:

            self._get_members(group, "team", project)
        else:

            teams = self.client._list_teams(project)

            if not teams:
                print("[-] INFO: No teams found")
                return

            if search:
                search_lower = search.lower()
                teams = [
                    team
                    for team in teams
                    if search_lower in team.get("name", "").lower()
                    or search_lower in team.get("projectName", "").lower()
                ]

                if not teams:
                    print(f"[-] INFO: No teams found matching '{search}'")
                    return
                print(f"[+] INFO: Found {len(teams)} matching teams")
            else:
                print(f"[+] INFO: Found {len(teams)} teams")

            table_header = f"{'Team Name':<50} | {'Project':<30} | {'Description':<50}"
            print(table_header + "\n" + "-" * len(table_header))

            for team in teams:
                team_name = (
                    team.get("name", "")[:50]
                    if len(team.get("name", "")) > 50
                    else team.get("name", "")
                )
                team_project = (
                    team.get("projectName", "")[:30]
                    if len(team.get("projectName", "")) > 30
                    else team.get("projectName", "")
                )
                team_description = (
                    team.get("description", "")[:50]
                    if len(team.get("description", "")) > 50
                    else team.get("description", "")
                )
                print(f"{team_name:<50} | {team_project:<30} | {team_description:<50}")

    def whoami(self):
        print("[*] Resolving current user...")

        try:
            pat_token = (
                self.client.pat_token if hasattr(self.client, "pat_token") else None
            )
            azure_token = self.client.get_access_token() if not pat_token else None
            headers = get_auth_headers(pat_token=pat_token, azure_token=azure_token)

            if hasattr(self.client, "request"):
                response = self.client.request(
                    "GET", self.client.org_url, headers=headers
                )
            else:
                response = rate_limiter.with_retry(requests.get)(
                    self.client.org_url, headers=headers, timeout=30
                )

            if response.status_code == 200:
                user_data = response.headers.get("X-Vss-Userdata", "")
                if user_data:
                    if ":" in user_data:
                        user_id, principal_name = user_data.split(":", 1)
                        self._get_user_details(principal_name, user_id)
                    else:
                        print(f"\tRaw User Data: {user_data}")
                else:
                    print("[-] ERROR: No user data found in response headers")
            elif response.status_code == 401:
                response_text = response.text.lower()
                if (
                    "expired" in response_text
                    or "invalid" in response_text
                    or "unauthorized" in response_text
                ):
                    print(
                        "[-] ERROR: The Personal Access Token used has expired or is invalid"
                    )
                    try:
                        error_data = json.loads(response.text)
                        if "message" in error_data:
                            print(f"\tAzure DevOps Error: {error_data['message']}")
                        else:
                            print(f"\tAzure DevOps Response: {response.text[:200]}...")
                    except Exception:
                        try:
                            title_match = re.search(
                                r"<title[^>]*>(.*?)</title>",
                                response.text,
                                re.IGNORECASE | re.DOTALL,
                            )
                            if title_match:
                                title = title_match.group(1).strip()
                                print(f"\tAzure DevOps Error: {title}")
                            else:
                                print(
                                    f"\tAzure DevOps Response: {response.text[:200]}..."
                                )
                        except Exception:
                            print(f"\tAzure DevOps Response: {response.text[:200]}...")
                else:
                    print("[-] ERROR: Authentication failed (HTTP 401)")
                    try:
                        error_data = json.loads(response.text)
                        if "message" in error_data:
                            print(f"\tAzure DevOps Error: {error_data['message']}")
                        else:
                            print(f"\tResponse: {response.text[:200]}...")
                    except Exception:
                        try:
                            title_match = re.search(
                                r"<title[^>]*>(.*?)</title>",
                                response.text,
                                re.IGNORECASE | re.DOTALL,
                            )
                            if title_match:
                                title = title_match.group(1).strip()
                                print(f"\tAzure DevOps Error: {title}")
                            else:
                                print(f"\tResponse: {response.text[:200]}...")
                        except Exception:
                            print(f"\tResponse: {response.text[:200]}...")
            elif response.status_code == 403:
                print(
                    "[-] ERROR: Access forbidden (HTTP 403)\n    The PAT token may not have sufficient permissions"
                )
            else:
                print(f"[-] ERROR: HTTP {response.status_code} - {response.text}")

        except requests.exceptions.RequestException as ex:
            print(f"[-] ERROR: Network request failed - {ex}")
        except Exception as ex:
            print(f"[-] ERROR: {ex}")

    def _get_user_details(self, principal_name: str, user_id: str = None):
        try:
            users = self.client._list_users()
            if not isinstance(users, list) or not users:
                return

            for user in users:
                if (
                    isinstance(user, dict)
                    and user.get("principalName", "").lower() == principal_name.lower()
                ):
                    print(
                        f"\n[*] User Details:\n\tUser ID: {user_id or user.get('id', 'Unknown')}\n\tDisplay Name: {user.get('displayName', 'Unknown')}\n\tEmail: {user.get('mailAddress', 'Unknown')}\n\tDescriptor: {user.get('descriptor', 'Unknown')}"
                    )
                    return

            print(f"[-] ERROR: User with principal name '{principal_name}' not found")

        except Exception as ex:
            print(f"[-] ERROR: {ex}")

    def _get_user_groups(self, principal_name: str, user_descriptor: str):
        try:
            if not user_descriptor:
                return

            memberships_response = self.client.graph_client.list_memberships(
                subject_descriptor=user_descriptor, direction="up"
            )

            if hasattr(memberships_response, "graph_memberships"):
                memberships = memberships_response.graph_memberships
            else:
                memberships = memberships_response

            user_groups = []
            for membership in memberships:
                try:
                    group_descriptor = membership.container_descriptor
                    group = self.client.graph_client.get_descriptor(group_descriptor)

                    if hasattr(group, "subject_kind") and group.subject_kind == "group":
                        user_groups.append(
                            {
                                "displayName": group.display_name or "",
                                "principalName": group.principal_name or "",
                                "description": group.description or "",
                                "descriptor": group_descriptor,
                            }
                        )
                except Exception as e:
                    print(f"WARNING: Failed to get group details: {e}")
                    continue

            if user_groups:
                print(f"[+] Found {len(user_groups)} group memberships")
                table_header = (
                    f"{'Group Name':<50} | {'Display Name':<50} | {'Description':<50}"
                )
                print(table_header + "\n" + "-" * len(table_header))

                for group in user_groups:
                    group_name = group.get("principalName", "Unknown")
                    display_name = group.get("displayName", "Unknown")
                    description = group.get("description", "No description")

                    group_name = (
                        group_name[:47] + "..." if len(group_name) > 50 else group_name
                    )
                    display_name = (
                        display_name[:47] + "..."
                        if len(display_name) > 50
                        else display_name
                    )
                    description = (
                        description[:47] + "..."
                        if len(description) > 50
                        else description
                    )

                    print(f"{group_name:<50} | {display_name:<50} | {description:<50}")
            else:
                print("[-] No group memberships found")

        except Exception as ex:
            print(f"[-] ERROR: {ex}")

    def _get_members(self, name: str, member_type: str = "group", project: str = None):
        try:
            if member_type == "group":
                print(f"\n[*] INFO: Retrieving group members\n[*] INFO: Group: {name}")
                groups = self.client._list_groups(project=None)
                group_descriptor = None

                for group in groups:
                    if group.get("displayName", "").lower() == name.lower():
                        group_descriptor = group.get("descriptor")
                        break

                if not group_descriptor:
                    print(f"[-] ERROR: Group '{name}' not found")
                    return

                members = self.client.list_group_members(group_descriptor)

            else:
                print(f"\n[*] INFO: Retrieving team members\n[*] INFO: Team: {name}")
                if project:
                    print(f"[*] INFO: Project: {project}")
                    members = self.client.list_team_members(project, name)
                else:
                    print("[-] INFO: Project is required to list team members")
                    return

            if not members:
                print(f"[-] INFO: No members found in this {member_type}")
                return

            self._display_table(
                members,
                ["displayName", "principalName", "mailAddress"],
                f"{member_type.title()} Members",
            )

        except Exception as ex:
            print(f"[-] ERROR getting {member_type} members: {ex}")

    def list_orgs(self):
        try:
            table_header = f"{'Organization Name':<50} | {'URL':<50} | {'Status':<20}"
            print(table_header + "\n" + "-" * len(table_header))

            org_name = (
                self.client.org_url.replace("https://dev.azure.com/", "")
                .replace("https://", "")
                .replace("dev.azure.com/", "")
            )
            org_name = org_name.split("/")[0] if "/" in org_name else org_name

            projects = self.client._list_projects() or []
            status = "Accessible" if projects is not None else "Not Accessible"

            print(f"{org_name:<50} | {self.client.org_url:<50} | {status:<20}")

        except Exception as ex:
            print(f"\n[-] ERROR: {ex}")
