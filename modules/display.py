import textwrap


class DisplayManager:
    @staticmethod
    def _wrap_text(text, width):
        if not text:
            return [""]
        text_str = str(text)
        if len(text_str) <= width:
            return [text_str]
        return textwrap.wrap(
            text_str, width=width, break_long_words=True, break_on_hyphens=True
        )

    @staticmethod
    def _truncate_text(text, width, suffix="..."):
        if not text:
            return ""
        text_str = str(text)
        if len(text_str) <= width:
            return text_str
        return text_str[: width - len(suffix)] + suffix

    @staticmethod
    def _get_column_value(item, col):
        if not isinstance(item, dict):
            return ""
        if col in item:
            return str(item[col])
        for k, v in item.items():
            if k.lower() == col.lower():
                return str(v)
        col_snake = col.lower().replace(" ", "_")
        for k, v in item.items():
            if k.lower().replace(" ", "_") == col_snake:
                return str(v)
        col_clean = col.lower().replace(" ", "").replace("_", "")
        for k, v in item.items():
            k_clean = k.lower().replace(" ", "").replace("_", "")
            if k_clean == col_clean:
                return str(v)
        return ""

    @staticmethod
    def display_table(data, columns, title="Data", max_width=50):
        if isinstance(data, dict) and "value" in data:
            items = data["value"]
        else:
            items = data if isinstance(data, list) else []

        if not items:
            print(f"No {title.lower()} found.")
            return

        print(f"INFO: Found {len(items)} {title.lower()}")

        col_widths = {}
        for col in columns:
            col_widths[col] = min(max_width, max(len(col), 15))

        for item in items:
            if isinstance(item, dict):
                for col in columns:
                    value = DisplayManager._get_column_value(item, col)
                    col_widths[col] = min(
                        max_width, max(col_widths[col], len(value), len(col))
                    )

        header_parts = []
        separator_parts = []
        for col in columns:
            width = col_widths[col]
            header_parts.append(f"{col:<{width}}")
            separator_parts.append("-" * width)

        print(" | ".join(header_parts))
        print("-".join(separator_parts))
        for item in items:
            if not isinstance(item, dict):
                continue

            row_parts = []
            for col in columns:
                value = DisplayManager._get_column_value(item, col)
                if not value or value == "None":
                    value = "N/A"
                width = col_widths[col]
                if len(value) > width:
                    value = value[: width - 3] + "..."
                row_parts.append(f"{value:<{width}}")
            print(" | ".join(row_parts))

    @staticmethod
    def display_vg(vg_data, project=None):
        if not vg_data:
            return

        projects = {}
        for vg in vg_data:
            vg_project = vg.get("projectName", "Unknown")
            if vg_project not in projects:
                projects[vg_project] = []
            projects[vg_project].append(vg)
        all_masked_vars = []
        for project_name, vg_list in projects.items():
            print(f"Project: {project_name}")
            print(f"  Variable Groups: {len(vg_list)}")
            print("-" * 60)

            for vg in vg_list:
                vg_name = vg.get("name", "")
                variables = vg.get("variables", {})
                var_count = len(variables) if variables else 0

                print(f"\n  {vg_name} ({var_count} variables)")

                if variables:
                    for var_name, var_info in variables.items():
                        value = var_info.get("value", "")
                        if var_info.get("isSecret", False):
                            print(f"\t{var_name}: {value}")
                            all_masked_vars.append(
                                {
                                    "name": var_name,
                                    "project": project_name,
                                    "group": vg_name,
                                }
                            )
                        elif value:
                            print(
                                f"\t{var_name}: {value[:50] + '...' if len(value) > 50 else value}"
                            )
                        else:
                            print(f"\t{var_name}: (empty)")
                else:
                    print("\t(no variables)")

        if all_masked_vars:
            print(
                "This format can be used to create yaml file to be used in the pipeline to extract the variables"
            )

            project_vars = {}
            for var in all_masked_vars:
                project_name = var["project"]
                if project_name not in project_vars:
                    project_vars[project_name] = {"groups": set(), "variables": []}
                project_vars[project_name]["groups"].add(var["group"])
                project_vars[project_name]["variables"].append(var["name"])

            for project_name, data in project_vars.items():
                print(f"Project: {project_name}")
                for group in sorted(data["groups"]):
                    print(f"  - group: {group}")
                print("  Variables:")
                variables = ", ".join([f"${var}" for var in data["variables"]])
                print(f"\t{variables}")

    @staticmethod
    def display_sf(sf_data, project=None):
        if not sf_data:
            print("INFO: No secure files found")
            return

        print(f"INFO: Found {len(sf_data)} secure files")
        columns = ["File Name", "Project", "Size", "Created"]

        header = " | ".join(f"{col:<20}" for col in columns)
        print(header + " \n " + "-" * len(header))

        for sf in sf_data:
            if not isinstance(sf, dict):
                continue

            sf_name = sf.get("name", "")
            sf_project = sf.get("projectName", sf.get("project", ""))
            sf_size = sf.get("size", 0)
            sf_created = sf.get("createdOn", "")

            row_data = {
                "File Name": sf_name,
                "Project": sf_project,
                "Size": f"{sf_size} bytes",
                "Created": sf_created,
            }

            row = " | ".join(f"{str(row_data.get(col, '')):<20}" for col in columns)
            print(row)

    @staticmethod
    def display_build_logs(builds):
        if not builds:
            print("INFO: No build logs found")
            return

        print(f"INFO: Found {len(builds)} build logs")
        for build in builds:
            if not isinstance(build, dict):
                continue

            build_id = build.get("id", "Unknown")
            build_name = build.get("definition", {}).get("name", "Unknown")
            build_status = build.get("status", "Unknown")
            build_result = build.get("result", "Unknown")

            print(f"  Build {build_id}: {build_name}")
            print(f"\tStatus: {build_status}\n\tResult: {build_result}")

    @staticmethod
    def display_search(matching_files, title="SEARCH RESULTS"):
        if not matching_files:
            print(f"[-] INFO: No {title.lower()} found")
            return

        print(f"\n[+] INFO: Found {len(matching_files)} {title.lower()}\n" + "=" * 80)

        for file_info in matching_files:
            if not isinstance(file_info, dict):
                continue

            file_path = file_info.get("path", "Unknown")
            repo_name = file_info.get("repository", {}).get("name", "Unknown")
            project_name = file_info.get("project", {}).get("name", "Unknown")

            print(f"Repository: {repo_name}\nProject: {project_name}")
            print(f"File: {file_path}\n" + "-" * 40)
