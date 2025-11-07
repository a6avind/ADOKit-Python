import sys
import os
import base64
import time
from typing import Any, Dict
from functools import wraps
from datetime import datetime


def timeout_handler(signum, frame):
    print("\n[*] INFO: Operation interrupted by user")
    sys.exit(0)


class DataObject:
    def __init__(self, data: Dict[str, Any], obj_type: str = "generic"):
        self.type = obj_type
        self.data = data
        for key, value in data.items():
            setattr(self, key, value)

    def __getattr__(self, name):
        return None

    def __str__(self):
        return f"{self.type}: {getattr(self, 'name', getattr(self, 'displayName', 'Unknown'))}"


def get_auth_headers(pat_token=None, azure_token=None):
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
    }

    if pat_token:
        headers["Authorization"] = (
            f"Basic {base64.b64encode(f':{pat_token}'.encode()).decode()}"
        )
    elif azure_token:
        headers["Authorization"] = f"Bearer {azure_token}"

    return headers


class RateLimiter:
    def __init__(self, max_retries=3, initial_backoff=1):
        self.max_retries = max_retries
        self.initial_backoff = initial_backoff

    def with_retry(self, func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            retries = 0
            backoff = self.initial_backoff

            while retries <= self.max_retries:
                try:
                    response = func(*args, **kwargs)

                    if hasattr(response, "status_code"):
                        if response.status_code == 429:
                            if retries < self.max_retries:
                                retry_after = int(
                                    response.headers.get("Retry-After", backoff)
                                )
                                print(
                                    f"[*] Rate limit hit (429), retrying in {retry_after}s... (attempt {retries + 1}/{self.max_retries})"
                                )
                                time.sleep(retry_after)
                                retries += 1
                                backoff *= 2
                                continue
                            else:
                                print(
                                    f"[-] ERROR: Rate limit exceeded after {self.max_retries} retries"
                                )
                                return response

                        elif response.status_code >= 500:
                            if retries < self.max_retries:
                                print(
                                    f"[*] Server error ({response.status_code}), retrying in {backoff}s... (attempt {retries + 1}/{self.max_retries})"
                                )
                                time.sleep(backoff)
                                retries += 1
                                backoff *= 2
                                continue
                            else:
                                print(
                                    f"[-] ERROR: Server error after {self.max_retries} retries"
                                )
                                return response

                    return response

                except Exception as e:
                    if retries < self.max_retries:
                        print(
                            f"[*] Request failed: {e}, retrying in {backoff}s... (attempt {retries + 1}/{self.max_retries})"
                        )
                        time.sleep(backoff)
                        retries += 1
                        backoff *= 2
                        continue
                    else:
                        raise

            return None

        return wrapper


rate_limiter = RateLimiter()


class Logger:
    def __init__(self, log_file=None, org_name=None):
        now = datetime.now()
        timestamp = now.strftime("%Y%m%d_%H%M%S")

        if not log_file:
            log_file = f"adokit_log_{timestamp}.txt"
            from modules.download import get_download_manager

            download_manager = get_download_manager(org_name)
            if download_manager and download_manager.session_dir:
                log_file = os.path.join(download_manager.session_dir, log_file)

        self.log_file = log_file
        self.session_timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
        self.original_stdout = sys.stdout
        self.original_stderr = sys.stderr
        self.log_handle = open(log_file, "w", encoding="utf-8")
        sys.stdout = self
        sys.stderr = self

    def write(self, text):
        self.original_stdout.write(text)
        self.log_handle.write(text)
        self.flush()

    def flush(self):
        self.original_stdout.flush()
        self.log_handle.flush()

    def __getattr__(self, name):
        return getattr(self.original_stdout, name)

    def log_secrets(self, secrets_data, project=None):
        if not secrets_data:
            return

        project_line = f"Project: {project}\n" if project else ""
        print(
            f"\n{'='*80}\nSECRETS EXTRACTION LOG\n{'='*80}\n{project_line}Timestamp: {self.session_timestamp}\nTotal Secrets: {len(secrets_data)}\n{'-' * 80}"
        )

        for i, secret in enumerate(secrets_data, 1):
            secret_type = secret.get("type", "Unknown")
            secret_value = secret.get("value", "")
            secret_source = secret.get("source", "Unknown")
            print(
                f"Secret #{i}:\n\tType: {secret_type}\n\tSource: {secret_source}\n\tValue: {secret_value}\n{'-' * 40}"
            )

    def log_command(self, command_args):
        command_str = " ".join(command_args)
        self.log_message("COMMAND", f"Executed: {command_str}")

    def log_message(self, msg_type, message, context=None):
        context_line = f"\n[{msg_type.upper()}] Context: {context}" if context else ""
        print(
            f"\n[{msg_type.upper()}] {self.session_timestamp}{context_line}\n[{msg_type.upper()}] Message: {message}\n{'-' * 80}"
        )

    def close(self):
        sys.stdout = self.original_stdout
        sys.stderr = self.original_stderr
        self.log_handle.close()
        print(f"[*] Log saved to: {self.log_file}")


def get_logger():
    return Logger()


try:
    from azure.devops.connection import Connection
    from azure.devops.v7_0.core.core_client import CoreClient
    from azure.devops.v7_0.git.git_client import GitClient
    from azure.devops.v7_0.identity.identity_client import IdentityClient
    from azure.devops.v7_0.member_entitlement_management.member_entitlement_management_client import (
        MemberEntitlementManagementClient,
    )
    from azure.devops.v7_0.member_entitlement_management.models import (
        UserEntitlement,
        AccessLevel,
        UserEntitlementOperationReference,
        UserEntitlementOperationResult,
    )
    from azure.devops.v7_0.work_item_tracking.work_item_tracking_client import (
        WorkItemTrackingClient,
    )
    from azure.devops.v7_0.pipelines.pipelines_client import PipelinesClient
    from azure.devops.v7_0.service_endpoint.service_endpoint_client import (
        ServiceEndpointClient,
    )
    from azure.devops.v7_0.wiki.wiki_client import WikiClient
    from azure.devops.v7_0.work.work_client import WorkClient
    from azure.devops.v7_1.core.core_client import CoreClient as TeamCoreClient
    from azure.devops.v7_0.identity.models import Identity
    from azure.devops.v7_0.graph.graph_client import GraphClient
    from azure.devops.v7_0.graph.models import GraphGroup, GraphUser, GraphMembership
    from azure.devops.v7_0.git.models import GitRepositoryCreateOptions
    from azure.devops.v7_0.pipelines.models import (
        CreatePipelineParameters,
        RunPipelineParameters,
    )
    from azure.identity import DefaultAzureCredential, ClientSecretCredential
    from azure.core.credentials import AccessToken
except ImportError as e:
    print(f"[-] ERROR: {e}")
    pass
