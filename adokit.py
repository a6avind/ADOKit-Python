import sys
import argparse
from modules.core import Logger, set_logger
from modules.download import (
    get_download_manager,
    reset_download_manager,
)
from modules.recon.project_repo import ProjectRepo
from modules.recon.iam import IAM
from modules.recon.search import Search
from modules.pipeline import PipelineOperations
from modules.admin import Admin
from modules.admin import list_pats, list_ssh_keys
from modules.recon.creds import Creds
from modules.display import DisplayManager
from modules.azcli import AzCli


def _execute_module(module: str, client, args_dict: dict):
    if module in ["listproject", "searchproject"]:
        projects = ProjectRepo(client).list_projects(args_dict.get("s"))
        if projects:
            data = [
                {
                    "name": p.name,
                    "description": p.description,
                    "state": p.state,
                    "visibility": p.visibility,
                    "last_update_time": p.last_update_time,
                }
                for p in projects
            ]
            (
                DisplayManager.display_table(
                    data,
                    ["name", "state", "visibility", "last_update_time", "description"],
                    "Projects",
                    max_width=200,
                )
                if data
                else print("No projects found.")
            )
        return
    elif module in ["listrepo", "searchrepo"]:
        repos = ProjectRepo(client).list_repos(args_dict.get("p"), args_dict.get("s"))
        if repos:
            data = [{"name": r.name, "project": r.project} for r in repos]
            (
                DisplayManager.display_table(
                    data, ["name", "project"], "Repositories", max_width=50
                )
                if data
                else print("No repositories found.")
            )
        return

    iam = IAM(client)
    modules = {
        "listuser": lambda: iam.list_users(args_dict.get("s")),
        "searchuser": lambda: iam.list_users(args_dict.get("s")),
        "listgroup": lambda: iam.list_groups(args_dict.get("s"), args_dict.get("g")),
        "searchgroup": lambda: iam.list_groups(args_dict.get("s"), ""),
        "listteam": lambda: iam.list_teams(
            args_dict.get("p"), args_dict.get("s"), args_dict.get("g")
        ),
        "searchteam": lambda: iam.list_teams(
            args_dict.get("p"), args_dict.get("s"), ""
        ),
        "whoami": lambda: iam.whoami(),
        "listorgs": lambda: iam.list_orgs(),
        "getgroupmembers": lambda: iam.list_groups("", args_dict.get("g")),
        "getteammembers": lambda: iam.list_teams(
            args_dict.get("p"), "", args_dict.get("g")
        ),
        "searchfile": lambda: Search(client).search_files(
            args_dict.get("s"), args_dict.get("p"), args_dict.get("download", False)
        ),
        "searchcode": lambda: Search(client).search_code(
            args_dict.get("s"), args_dict.get("p"), args_dict.get("download", False)
        ),
        "getpipelinesecrets": lambda: PipelineOperations(client)._analyze_secrets(
            args_dict.get("p")
        ),
        "getsecurefiles": lambda: PipelineOperations(client)._get_secure_files(
            args_dict.get("p")
        ),
        "deploy": lambda: print(
            "\n[!] WARNING: This feature is currently in testing and not available.\n"
            "[!] The deploy functionality is under development.\n"
            "[!] Exiting...\n"
        ),
        "getbuildlogs": lambda: PipelineOperations(client)._get_logs(
            args_dict.get("p"), args_dict.get("id")
        ),
        "adduser": lambda: Admin(client).add_user(
            args_dict.get("user"), args_dict.get("license", "express")
        ),
        "addbuildadmin": lambda: Admin(client).add_build_admin(
            args_dict.get("user"), args_dict.get("p")
        ),
        "addprojectadmin": lambda: Admin(client).add_project_admin(
            args_dict.get("user"), args_dict.get("p")
        ),
        "addcollectionadmin": lambda: Admin(client).add_collection_admin(
            args_dict.get("user")
        ),
        "removebuildadmin": lambda: Admin(client).remove_build_admin(
            args_dict.get("user"), args_dict.get("p")
        ),
        "removeprojectadmin": lambda: Admin(client).remove_project_admin(
            args_dict.get("user"), args_dict.get("p")
        ),
        "removecollectionadmin": lambda: Admin(client).remove_collection_admin(
            args_dict.get("user")
        ),
        "listpat": lambda: list_pats(client, args_dict.get("user")),
        "listsshkey": lambda: list_ssh_keys(client, args_dict.get("user")),
        "creds": lambda: Creds(client).execute(
            args_dict.get("p"), args_dict.get("download", False)
        ),
    }

    if module not in modules:
        raise ValueError(f"Module '{module}' not found")
    modules[module]()


def _validate_inputs(args: dict):
    if not args.get("module"):
        raise ValueError("Module name is required")
    if not args.get("u"):
        raise ValueError("Organization URL is required")

    cred = args.get("credential")
    if cred and len(cred) < 10:
        raise ValueError("Invalid credential format - too short")

    url = args.get("u")
    if not url or not url.startswith("https://"):
        raise ValueError("Invalid organization URL format")
    from urllib.parse import urlparse
    try:
        parsed = urlparse(url)
        hostname = parsed.hostname
        if not hostname or not (hostname == "dev.azure.com" or hostname.endswith(".visualstudio.com")):
            raise ValueError("Unauthorized host: organization URL must target dev.azure.com or visualstudio.com")
    except Exception as e:
        raise ValueError(f"Invalid organization URL format: {e}")

    proj = args.get("p")
    if (
        proj
        and proj.lower() != "all"
        and (
            not isinstance(proj, str)
            or len(proj) > 256
            or any(c in proj for c in ["<", ">", "&", '"', "'"])
        )
    ):
        raise ValueError("Invalid project name")

    usr = args.get("user")
    if usr and (
        not isinstance(usr, str)
        or len(usr) > 256
        or not (
            "@" in usr
            or usr.replace(".", "").replace("-", "").replace("_", "").isalnum()
        )
    ):
        raise ValueError("Invalid user email/name format")


def _setup_logging_and_download(module: str, args: dict, org_name: str):
    logger, download_manager = None, None
    if module in {
        "searchfile",
        "searchcode",
        "getpipelinesecrets",
        "getsecurefiles",
        "getbuildlogs",
        "deploy",
    } or args.get("download", False):
        reset_download_manager()
        logger = Logger(org_name=org_name)
        set_logger(logger)
        download_manager = get_download_manager(org_name=org_name)
        logger.log_command(
            [module]
            + [
                f"-{k}" if len(k) == 1 else f"--{k}"
                for k, v in args.items()
                if v and k != "credential"
            ]
        )
    return logger, download_manager


def _authenticate_client(args: dict):
    cred, url = args["credential"], args["u"]
    proxy = args.get("proxy")
    auth_type = (
        "Azure AD" if not cred else ("PAT" if not cred.startswith("eyJ0") else "JWT")
    )
    print(f"[*] Module: {args.get('module')}\n[*] Target: {url}\n")

    try:
        if auth_type == "Azure AD":
            client = AzCli(url, pat_token=None, proxy=proxy)
            success, method = client.get_access_token(verify_only=True)
            print(
                f"[+] Authentication: ({method})"
                if success
                else f"Failed using {method}. Please run 'az login' to authenticate with Azure AD"
            )
            if not success:
                raise RuntimeError(
                    f"Failed using {method}. Please run 'az login' to authenticate with Azure AD"
                )
        else:
            print(f"[+] Authentication Using {auth_type}")
            client = AzCli(url, pat_token=cred, proxy=proxy)
        return client
    except Exception as e:
        raise (
            RuntimeError(f"Authentication failed: {e}")
            if not isinstance(e, RuntimeError)
            else e
        )


def _print_download_summary(download_manager):
    summary = download_manager.get_session_summary()
    if summary and summary.get("total_files", 0) > 0:
        print(
            f"\n{'='*80}\nDOWNLOAD SUMMARY\n{'='*80}\nSession Directory: {summary['session_dir']}\nTotal Files Downloaded: {summary['total_files']}\n{'-' * 80}"
        )
        for dir_type, dir_info in summary["directories"].items():
            if dir_info["file_count"] > 0:
                print(
                    f"{dir_type.upper()}: {dir_info['file_count']} files\n  Location: {dir_info['path']}"
                )
        print(f"{'='*80}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="ADOKit-Python - Azure DevOps Security Toolkit",
        epilog="Available modules: whoami, listorgs, listproject, searchproject, listrepo, searchrepo, listuser, searchuser, listgroup, searchgroup, listteam, searchteam, getgroupmembers, getteammembers, searchfile, searchcode, getpipelinesecrets, getsecurefiles, deploy, getbuildlogs, listpat, listsshkey, adduser, addprojectadmin, addbuildadmin, addcollectionadmin, removeprojectadmin, removebuildadmin, removecollectionadmin, creds",
    )
    parser.add_argument("module", help="Module to execute")
    parser.add_argument(
        "-c",
        "--credential",
        help="Authentication credential (PAT token). If not provided, will use Azure AD authentication for signed-in user",
    )
    parser.add_argument("-u", "-url", help="Azure DevOps organization URL")
    parser.add_argument("-s", "-search", help="Search term")
    parser.add_argument("-p", "-project", help="Project name")
    parser.add_argument("-g", "-group", help="Group name")
    parser.add_argument("-user", help="User name for admin modules")
    parser.add_argument(
        "-license", default="express", help="License type (express, basic, stakeholder)"
    )
    parser.add_argument(
        "--download", action="store_true", help="Download files found during search"
    )
    parser.add_argument("--id", help="Build ID for getbuildlogs module")
    parser.add_argument("-proxy", help="Proxy URL (e.g., socks5://localhost:9090)")
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Bypass interactive prompts and confirm actions automatically",
    )

    args = parser.parse_args()
    args_dict = vars(args)
    logger = download_manager = None

    try:
        _validate_inputs(args_dict)
        logger, download_manager = _setup_logging_and_download(
            args.module, args_dict, args_dict["u"]
        )
        client = _authenticate_client(args_dict)
        _execute_module(args.module, client, args_dict)
    except (ValueError, RuntimeError) as e:
        print(f"[-] ERROR: {e}")
        parser.print_help() if isinstance(e, ValueError) else None
        sys.exit(1)
    except Exception as e:
        print(f"[-] ERROR: {e}")
        sys.exit(1)
    finally:
        if download_manager:
            _print_download_summary(download_manager)
        if logger:
            logger.close()
