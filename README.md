# ADOKit-Python

Python port of [ADOKit](https://github.com/xforcered/ADOKit) - Azure DevOps Services Attack Toolkit.

## Description

ADOKit-Python is a Python port of the original C# ADOKit tool that can be used to attack Azure DevOps Services by taking advantage of the available REST API.

## 🏗️ Architecture

### **Module Structure**
```
modules/
├── core.py              # Core utilities, rate limiting, logging
├── azcli.py             # Azure DevOps SDK client
├── pipeline.py          # Pipeline operations
├── admin.py             # Administrative operations (incl. PAT/SSH)
├── display.py           # Display utilities
├── download.py          # Download functionality
└── recon/               # Reconnaissance modules
    ├── iam.py           # IAM operations
    ├── creds.py         # Credential scanning
    ├── search.py        # Search operations
    └── project_repo.py  # Project and repository operations
```

## Command Modules

### Reconnaissance
- **whoami**: Validate Azure DevOps access and display current user information
- **listorgs**: List organizations accessible with current credentials
- **listproject / searchproject**: List/search projects
- **listrepo / searchrepo**: List/search repositories
- **listuser / searchuser**: List/search users
- **listgroup / searchgroup**: List/search groups
- **listteam / searchteam**: List/search teams
- **getgroupmembers**: Show members of a specific group (`-g`)
- **getteammembers**: Show members of a specific team (`-g`, `-p`)
- **searchcode**: Search code across repositories with download capability
- **searchfile**: Search files across repositories with download capability
- **getpipelinesecrets**: Extract pipeline secrets, variable groups, and service connections
- **getbuildlogs**: Get build logs for projects (use `--id` when needed)
- **creds**: Extract credentials and sensitive information from files

### Persistence
- **listpat**: List existing PATs
- **listsshkey**: List SSH keys

### Privilege Escalation
- **addprojectadmin**: Add project administrator
- **removeprojectadmin**: Remove project administrator
- **addbuildadmin**: Add build administrator
- **removebuildadmin**: Remove build administrator
- **addcollectionadmin**: Add collection administrator
- **removecollectionadmin**: Remove collection administrator
 - **adduser**: Add user to organization (optional `-license`)

## Installation

```bash
git clone <repository-url>
cd ADOKit-Python
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

```bash
source venv/bin/activate  # On Windows: venv\Scripts\activate

python adokit.py <module> -c <credential> -u <url> [options]

python adokit.py <module> -u <url> [options]

python adokit.py --help
```

### Arguments/Options

- `-c, --credential`: API key, JWT token, or UserAuthentication cookie
- `-u, --url`: Azure DevOps organization URL (e.g., https://dev.azure.com/yourorg)
- `-p, --project`: Project name or "all" for all projects
- `-s, --search`: Search term for filtering results
- `-g, --group`: Group name for group-specific operations
- `--user`: Username for user-specific operations
- `--download`: Download matching files (for search modules)
- `--proxy`: Proxy URL (e.g., socks5://localhost:9090)
- `--id`: Build ID (for `getbuildlogs`)
- `-license`: License type for `adduser` (express, basic, stakeholder)

### Examples

```bash
# Get current user information and verify organization (PAT)
python adokit.py whoami -c your_pat_token -u https://dev.azure.com/yourorg

# Get current user information (Azure AD - requires az login)
python adokit.py whoami -u https://dev.azure.com/yourorg

# List all projects (PAT)
python adokit.py listproject -c your_pat_token -u https://dev.azure.com/yourorg

# List all projects (Azure AD)
python adokit.py listproject -u https://dev.azure.com/yourorg

# Search for projects
python adokit.py searchproject -c your_pat_token -u https://dev.azure.com/yourorg -s "test"

# List all repositories
python adokit.py listrepo -c your_pat_token -u https://dev.azure.com/yourorg

# Search for repositories
python adokit.py searchrepo -c your_pat_token -u https://dev.azure.com/yourorg -s "test"

# List all users
python adokit.py listuser -c your_pat_token -u https://dev.azure.com/yourorg

# Search for users
python adokit.py searchuser -c your_pat_token -u https://dev.azure.com/yourorg -s "john"

# Get pipeline secrets, variables, variable groups, and service connections for a specific project
python adokit.py getpipelinesecrets -c your_pat_token -u https://dev.azure.com/yourorg -p "MyProject"

# Get pipeline secrets for all projects
python adokit.py getpipelinesecrets -c your_pat_token -u https://dev.azure.com/yourorg -p "all"

# Search for files and download them
python adokit.py searchfile -c your_pat_token -u https://dev.azure.com/yourorg -s "config" -p "MyProject" --download

# Search for multiple file patterns (comma-separated)
python adokit.py searchfile -c your_pat_token -u https://dev.azure.com/yourorg -s "config,yml,yaml" -p "MyProject" --download

# Search for code patterns
python adokit.py searchcode -c your_pat_token -u https://dev.azure.com/yourorg -s "password" -p "MyProject" --download

# Search for multiple code patterns (comma-separated)
python adokit.py searchcode -c your_pat_token -u https://dev.azure.com/yourorg -s "password,secret,key" -p "MyProject" --download

# Deploy pipeline (single project)
python adokit.py deploy -c your_pat_token -u https://dev.azure.com/yourorg -p "MyProject"

# Deploy pipeline to all projects
python adokit.py deploy -c your_pat_token -u https://dev.azure.com/yourorg -p "all"
```

## Authentication

ADOKit-Python supports 2 authentication methods:

1. **Personal Access Token (PAT)**: `your_pat_token`
2. **Azure AD Authentication**: Requires `az login` (no credential needed)

### Examples

```bash
# Using PAT token
python adokit.py whoami -c your_pat_token -u https://dev.azure.com/yourorg

# Using Azure AD (requires az login first)
python adokit.py whoami -u https://dev.azure.com/yourorg
```

### Working Modules

#### Core Reconnaissance
- **whoami**: Display current user information and organization verification
- **listproject**: List all projects in the organization (includes search)
- **listrepo**: List all repositories in the organization (includes search)
- **listgroup**: List all groups in the organization (includes search)
- **listuser**: List all users in the organization (includes search)
- **listteam**: List all teams in the organization (includes search + team members)

#### Search & Download
- **searchfile**: Search for files across repositories with download capability
- **searchcode**: Search for code patterns across repositories with download capability
- **creds**: Extract credentials and sensitive information from files

#### Pipeline & Infrastructure
- **getpipelinesecrets**: Comprehensive pipeline secrets extraction and analysis (includes variables, variable groups, and service connections)
- **getsecurefiles**: List and extract secure files
- **getbuildlogs**: Get build logs for projects

#### Offensive Operations
- **deploy**: Deploy and execute pipelines

#### Persistence & Administration
- **listpat**: List existing PATs
- **listsshkey**: List SSH keys
- **adduser**: Add user to organization (optional `-license`)
- **addprojectadmin**: Add project administrator
- **removeprojectadmin**: Remove project administrator
- **addbuildadmin**: Add build administrator
- **removebuildadmin**: Remove build administrator
- **addcollectionadmin**: Add collection administrator
- **removecollectionadmin**: Remove collection administrator

### ⚠️ API Limitations

Some Azure DevOps organizations may have restricted access to certain APIs:
- **User Management APIs**: May be restricted in some organizations
- **Group Management APIs**: May be restricted in some organizations
- **Team Management APIs**: May be restricted in some organizations

The tool gracefully handles these limitations and provides clear error messages when APIs are not available.

## Security Considerations

- This tool is designed for **authorized use only**
- Always ensure you have proper authorization before using this tool
- Be aware of your organization's security policies and compliance requirements
- Downloaded files may contain sensitive information - handle with care

## Troubleshooting

### Common Issues

1. **"No response received from server"**: This usually indicates API limitations in your organization
2. **Import errors**: Ensure all dependencies are installed with `pip install -r requirements.txt`
3. **Authentication failures**: Verify your PAT token has appropriate permissions

## References

- [Original ADOKit (C#)](https://github.com/xforcered/ADOKit) - Azure DevOps Services Attack Toolkit
- [Azure DevOps REST API Documentation](https://learn.microsoft.com/en-us/rest/api/azure/devops/?view=azure-devops-rest-7.1)
- [Azure DevOps User Guide](https://learn.microsoft.com/en-us/azure/devops/user-guide/what-is-azure-devops?view=azure-devops)

## License

MIT License

## Disclaimer

This tool is for educational and authorized use only. Always ensure you have proper authorization before using this tool against any Azure DevOps organization. The authors are not responsible for any misuse of this tool.