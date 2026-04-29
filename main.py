#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简易命令行包管理器 - 主入口
功能：
- 命令行参数解析
- 子命令分发
- 用户交互界面
- 错误处理和输出格式化

使用方法:
    python main.py install <package>
    python main.py uninstall <package>
    python main.py upgrade <package>
    python main.py list
    python main.py search <query>
    python main.py show <package>
    python main.py repo list
    python main.py repo switch <name>
    python main.py rollback
    python main.py history
"""

import argparse
import sys
from pathlib import Path
from typing import Optional, List

# 添加当前目录到模块搜索路径
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir))

from config import get_config, ConfigManager
from repository import get_repository_manager, RepositoryManager
from package_manager import get_package_manager, PackageManager


class SPMShell:
    """简易包管理器命令行界面"""
    
    def __init__(self):
        """初始化命令行界面"""
        self.config = get_config()
        self.repo_manager = get_repository_manager()
        self.pkg_manager = get_package_manager()
    
    def print_header(self, title: str):
        """打印标题头"""
        print("=" * 60)
        print(f"  {title}")
        print("=" * 60)
    
    def print_success(self, message: str):
        """打印成功消息"""
        print(f"[OK] {message}")
    
    def print_error(self, message: str):
        """打印错误消息"""
        print(f"[ERROR] {message}", file=sys.stderr)
    
    def print_warning(self, message: str):
        """打印警告消息"""
        print(f"[WARNING] {message}")
    
    def print_info(self, message: str):
        """打印信息消息"""
        print(f"[INFO] {message}")
    
    # ==================== 子命令实现 ====================
    
    def cmd_install(self, args: argparse.Namespace) -> int:
        """
        安装包命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码 (0=成功, 非0=失败)
        """
        package = args.package
        upgrade = args.upgrade
        force = args.force
        no_deps = args.no_deps
        
        if upgrade:
            self.print_header(f"Upgrading Package: {package}")
        else:
            self.print_header(f"Installing Package: {package}")
        
        if force:
            self.print_warning("Force mode enabled - will overwrite existing packages")
        if no_deps:
            self.print_warning("Dependency installation disabled")
        
        # 执行安装
        success, message, record = self.pkg_manager.install(
            package_spec=package,
            upgrade=upgrade,
            force=force,
            no_deps=no_deps
        )
        
        print()
        if success:
            self.print_success(message)
            return 0
        else:
            self.print_error(message)
            return 1
    
    def cmd_uninstall(self, args: argparse.Namespace) -> int:
        """
        卸载包命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        package = args.package
        force = args.force
        remove_deps = args.remove_deps
        
        self.print_header(f"Uninstalling Package: {package}")
        
        if force:
            self.print_warning("Force mode enabled - will remove even if other packages depend on it")
        if remove_deps:
            self.print_warning("Will also remove unused dependencies")
        
        # 执行卸载
        success, message, record = self.pkg_manager.uninstall(
            package_name=package,
            force=force,
            remove_deps=remove_deps
        )
        
        print()
        if success:
            self.print_success(message)
            return 0
        else:
            self.print_error(message)
            return 1
    
    def cmd_upgrade(self, args: argparse.Namespace) -> int:
        """
        升级包命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        package = args.package
        version = args.version
        
        if version:
            self.print_header(f"Upgrading Package: {package} to version {version}")
        else:
            self.print_header(f"Upgrading Package: {package} (to latest version)")
        
        # 执行升级
        success, message, record = self.pkg_manager.upgrade(
            package_name=package,
            to_version=version
        )
        
        print()
        if success:
            self.print_success(message)
            return 0
        else:
            self.print_error(message)
            return 1
    
    def cmd_list(self, args: argparse.Namespace) -> int:
        """
        列出已安装包命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        self.print_header("Installed Packages")
        
        packages = self.pkg_manager.list_installed()
        
        if not packages:
            print("No packages installed.")
            return 0
        
        # 格式化输出
        print(f"{'Package':<25} {'Version':<15} {'Installed At'}")
        print("-" * 60)
        
        for pkg in sorted(packages, key=lambda p: p.name.lower()):
            from datetime import datetime
            try:
                install_time = datetime.fromisoformat(pkg.install_time)
                time_str = install_time.strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                time_str = pkg.install_time[:19] if pkg.install_time else "Unknown"
            
            print(f"{pkg.name:<25} {pkg.version:<15} {time_str}")
        
        print("-" * 60)
        print(f"Total: {len(packages)} package(s) installed")
        
        return 0
    
    def cmd_search(self, args: argparse.Namespace) -> int:
        """
        搜索包命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        query = args.query
        
        self.print_header(f"Searching for: '{query}'")
        
        # 搜索包
        results = self.repo_manager.search_packages(query)
        
        if not results:
            print(f"No packages found matching '{query}'")
            return 0
        
        print(f"Found {len(results)} package(s):\n")
        
        for result in results:
            name = result.get("name", "Unknown")
            latest_version = result.get("latest_version", "Unknown")
            description = result.get("description", "No description available")
            
            print(f"  {name} ({latest_version})")
            print(f"      {description}")
            print()
        
        return 0
    
    def cmd_show(self, args: argparse.Namespace) -> int:
        """
        显示包详情命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        package = args.package
        
        self.print_header(f"Package Info: {package}")
        
        # 获取包信息
        info = self.pkg_manager.show_package(package)
        
        if not info:
            self.print_error(f"Package '{package}' not found")
            return 1
        
        # 显示信息
        print(f"Name:         {info.get('name', 'N/A')}")
        
        if not info.get("installed"):
            # 未安装
            print(f"Status:       {info.get('status', 'Not installed')}")
            print(f"Latest:       {info.get('latest_version', 'N/A')}")
        else:
            # 已安装
            print(f"Status:       {info.get('status', 'Installed')}")
            print(f"Installed:    {info.get('installed_version', 'N/A')}")
            print(f"Latest:       {info.get('latest_version', 'N/A')}")
            
            if info.get("outdated"):
                print(f"Update:       Available (outdated)")
            else:
                print(f"Update:       Up-to-date")
            
            print(f"Installed at: {info.get('install_time', 'N/A')}")
            print(f"Location:     {info.get('location', 'N/A')}")
        
        print()
        print(f"Description:  {info.get('description', 'No description')}")
        
        if info.get("author"):
            print(f"Author:       {info.get('author')}")
        if info.get("license"):
            print(f"License:      {info.get('license')}")
        
        # 依赖信息
        deps = info.get("dependencies", [])
        if deps:
            print()
            print("Dependencies:")
            for dep in deps:
                print(f"  - {dep}")
        
        # 被依赖信息
        required_by = info.get("required_by", [])
        if required_by:
            print()
            print("Required by:")
            for pkg in required_by:
                print(f"  - {pkg}")
        
        return 0
    
    def cmd_repo_list(self, args: argparse.Namespace) -> int:
        """
        列出仓库命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        self.print_header("Configured Repositories")
        
        repos = self.repo_manager.list_repositories()
        current_name, current_url = self.repo_manager.get_current_repository()
        
        print(f"{'Name':<12} {'Status':<8} {'URL'}")
        print("-" * 60)
        
        for name, url in sorted(repos.items()):
            status = "* ACTIVE" if name == current_name else ""
            print(f"{name:<12} {status:<8} {url}")
        
        return 0
    
    def cmd_repo_switch(self, args: argparse.Namespace) -> int:
        """
        切换仓库命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        name = args.name
        
        self.print_header(f"Switching Repository to: {name}")
        
        success = self.repo_manager.switch_repository(name)
        
        if success:
            current_name, current_url = self.repo_manager.get_current_repository()
            self.print_success(f"Switched to repository: {current_name}")
            print(f"  URL: {current_url}")
            return 0
        else:
            self.print_error(f"Repository '{name}' not found")
            repos = self.repo_manager.list_repositories()
            print(f"Available repositories: {', '.join(repos.keys())}")
            return 1
    
    def cmd_repo_add(self, args: argparse.Namespace) -> int:
        """
        添加仓库命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        name = args.name
        url = args.url
        
        self.print_header(f"Adding Repository: {name}")
        
        success = self.repo_manager.add_repository(name, url)
        
        if success:
            self.print_success(f"Added repository: {name}")
            print(f"  URL: {url}")
            return 0
        else:
            self.print_error(f"Failed to add repository '{name}'")
            return 1
    
    def cmd_repo_remove(self, args: argparse.Namespace) -> int:
        """
        移除仓库命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        name = args.name
        
        self.print_header(f"Removing Repository: {name}")
        
        success = self.repo_manager.remove_repository(name)
        
        if success:
            self.print_success(f"Removed repository: {name}")
            return 0
        else:
            self.print_error(
                f"Cannot remove repository '{name}'. "
                f"It may be the default repository or currently in use."
            )
            return 1
    
    def cmd_rollback(self, args: argparse.Namespace) -> int:
        """
        回滚命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        operation_id = args.operation_id
        
        if operation_id:
            self.print_header(f"Rolling Back Operation: {operation_id}")
        else:
            self.print_header("Rolling Back Last Failed Operation")
        
        success, message = self.pkg_manager.rollback(operation_id)
        
        if success:
            self.print_success(message)
            return 0
        else:
            self.print_error(message)
            return 1
    
    def cmd_history(self, args: argparse.Namespace) -> int:
        """
        显示操作历史命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        package = args.package
        limit = args.limit or 20
        
        if package:
            self.print_header(f"Operation History for: {package}")
        else:
            self.print_header("Recent Operation History")
        
        history = self.pkg_manager.get_operation_history(
            package_name=package,
            limit=limit
        )
        
        if not history:
            print("No operation history found.")
            return 0
        
        # 格式化输出
        print(f"{'ID':<10} {'Type':<10} {'Package':<20} {'Version':<12} {'Status':<12} {'Time'}")
        print("-" * 80)
        
        for record in history:
            from datetime import datetime
            try:
                timestamp = datetime.fromisoformat(record.timestamp)
                time_str = timestamp.strftime("%Y-%m-%d %H:%M")
            except Exception:
                time_str = record.timestamp[:16] if record.timestamp else "Unknown"
            
            # 状态颜色标记
            status = record.status
            status_display = status
            
            print(
                f"{record.id[:8]:<10} "
                f"{record.type:<10} "
                f"{record.package_name:<20} "
                f"{record.version:<12} "
                f"{status_display:<12} "
                f"{time_str}"
            )
            
            # 如果有错误，显示错误信息
            if record.error_message:
                print(f"           Error: {record.error_message[:50]}...")
        
        return 0
    
    def cmd_config_show(self, args: argparse.Namespace) -> int:
        """
        显示配置命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        self.print_header("Current Configuration")
        
        config = self.config.get_config()
        
        print(f"Config directory: {self.config.config_dir}")
        print(f"Install directory: {self.config.install_dir}")
        print(f"Cache directory: {self.config.cache_dir}")
        print(f"Log directory: {self.config.log_dir}")
        print(f"Current repository: {self.config.current_repo}")
        print()
        
        print("Repositories:")
        for name, url in config.get("repositories", {}).items():
            marker = " *" if name == self.config.current_repo else ""
            print(f"  {name}{marker}: {url}")
        
        return 0
    
    def cmd_config_reset(self, args: argparse.Namespace) -> int:
        """
        重置配置命令
        
        Args:
            args: 命令行参数
            
        Returns:
            int: 退出码
        """
        self.print_header("Resetting Configuration to Default")
        
        # 确认提示
        if not args.yes:
            response = input(
                "This will reset all configuration to default. Continue? [y/N]: "
            )
            if response.lower() not in ["y", "yes"]:
                print("Operation cancelled.")
                return 0
        
        success = self.config.reset_default()
        
        if success:
            self.print_success("Configuration reset to default")
            return 0
        else:
            self.print_error("Failed to reset configuration")
            return 1


def create_parser() -> argparse.ArgumentParser:
    """
    创建命令行参数解析器
    
    Returns:
        argparse.ArgumentParser: 参数解析器
    """
    parser = argparse.ArgumentParser(
        prog="spm",
        description="Simple Package Manager - 简易命令行包管理器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  spm install requests            # 安装包
  spm install requests>=2.25.0    # 安装指定版本范围
  spm uninstall requests           # 卸载包
  spm upgrade requests             # 升级到最新版本
  spm list                         # 列出已安装的包
  spm search flask                 # 搜索包
  spm show requests                # 显示包详情
  spm repo list                    # 列出配置的源
  spm repo switch aliyun           # 切换源
  spm history                      # 查看操作历史
  spm rollback                     # 回滚最近失败的操作
        """
    )
    
    # 添加版本参数
    parser.add_argument(
        "-v", "--version",
        action="version",
        version="Simple Package Manager (spm) 1.0.0"
    )
    
    # 创建子命令解析器
    subparsers = parser.add_subparsers(
        title="子命令",
        dest="command",
        help="可用的子命令"
    )
    
    # ==================== install 子命令 ====================
    install_parser = subparsers.add_parser(
        "install",
        help="安装包",
        description="安装一个或多个包及其依赖"
    )
    install_parser.add_argument(
        "package",
        help="包名（可包含版本约束，如 requests>=2.25.0）"
    )
    install_parser.add_argument(
        "-U", "--upgrade",
        action="store_true",
        help="升级已安装的包"
    )
    install_parser.add_argument(
        "-f", "--force",
        action="store_true",
        help="强制安装（覆盖已存在的版本）"
    )
    install_parser.add_argument(
        "--no-deps",
        action="store_true",
        help="不安装依赖"
    )
    install_parser.set_defaults(func="cmd_install")
    
    # ==================== uninstall 子命令 ====================
    uninstall_parser = subparsers.add_parser(
        "uninstall",
        help="卸载包",
        description="卸载已安装的包"
    )
    uninstall_parser.add_argument(
        "package",
        help="要卸载的包名"
    )
    uninstall_parser.add_argument(
        "-f", "--force",
        action="store_true",
        help="强制卸载（即使有其他包依赖它）"
    )
    uninstall_parser.add_argument(
        "--remove-deps",
        action="store_true",
        help="同时卸载不再需要的依赖"
    )
    uninstall_parser.set_defaults(func="cmd_uninstall")
    
    # ==================== upgrade 子命令 ====================
    upgrade_parser = subparsers.add_parser(
        "upgrade",
        help="升级包",
        description="升级包到新版本"
    )
    upgrade_parser.add_argument(
        "package",
        help="要升级的包名"
    )
    upgrade_parser.add_argument(
        "--version",
        default=None,
        help="指定目标版本（默认升级到最新版本）"
    )
    upgrade_parser.set_defaults(func="cmd_upgrade")
    
    # ==================== list 子命令 ====================
    list_parser = subparsers.add_parser(
        "list",
        help="列出已安装的包",
        description="显示所有已安装的包"
    )
    list_parser.set_defaults(func="cmd_list")
    
    # ==================== search 子命令 ====================
    search_parser = subparsers.add_parser(
        "search",
        help="搜索包",
        description="在仓库中搜索包"
    )
    search_parser.add_argument(
        "query",
        help="搜索关键词"
    )
    search_parser.set_defaults(func="cmd_search")
    
    # ==================== show 子命令 ====================
    show_parser = subparsers.add_parser(
        "show",
        help="显示包详情",
        description="显示包的详细信息"
    )
    show_parser.add_argument(
        "package",
        help="包名"
    )
    show_parser.set_defaults(func="cmd_show")
    
    # ==================== repo 子命令组 ====================
    repo_parser = subparsers.add_parser(
        "repo",
        help="软件源管理",
        description="管理软件源仓库配置"
    )
    repo_subparsers = repo_parser.add_subparsers(
        dest="repo_command",
        help="源管理子命令"
    )
    
    # repo list
    repo_list_parser = repo_subparsers.add_parser(
        "list",
        help="列出所有配置的源"
    )
    repo_list_parser.set_defaults(func="cmd_repo_list")
    
    # repo switch
    repo_switch_parser = repo_subparsers.add_parser(
        "switch",
        help="切换当前使用的源"
    )
    repo_switch_parser.add_argument(
        "name",
        help="源名称"
    )
    repo_switch_parser.set_defaults(func="cmd_repo_switch")
    
    # repo add
    repo_add_parser = repo_subparsers.add_parser(
        "add",
        help="添加新的软件源"
    )
    repo_add_parser.add_argument(
        "name",
        help="源名称"
    )
    repo_add_parser.add_argument(
        "url",
        help="源 URL"
    )
    repo_add_parser.set_defaults(func="cmd_repo_add")
    
    # repo remove
    repo_remove_parser = repo_subparsers.add_parser(
        "remove",
        help="移除软件源"
    )
    repo_remove_parser.add_argument(
        "name",
        help="源名称"
    )
    repo_remove_parser.set_defaults(func="cmd_repo_remove")
    
    # ==================== rollback 子命令 ====================
    rollback_parser = subparsers.add_parser(
        "rollback",
        help="回滚操作",
        description="回滚失败的安装/卸载操作"
    )
    rollback_parser.add_argument(
        "operation_id",
        nargs="?",
        default=None,
        help="操作ID（可选，默认回滚最近失败的操作）"
    )
    rollback_parser.set_defaults(func="cmd_rollback")
    
    # ==================== history 子命令 ====================
    history_parser = subparsers.add_parser(
        "history",
        help="查看操作历史",
        description="显示安装/卸载操作历史"
    )
    history_parser.add_argument(
        "-p", "--package",
        default=None,
        help="过滤指定包的历史"
    )
    history_parser.add_argument(
        "-n", "--limit",
        type=int,
        default=20,
        help="显示最近N条记录（默认20）"
    )
    history_parser.set_defaults(func="cmd_history")
    
    # ==================== config 子命令组 ====================
    config_parser = subparsers.add_parser(
        "config",
        help="配置管理",
        description="管理包管理器配置"
    )
    config_subparsers = config_parser.add_subparsers(
        dest="config_command",
        help="配置管理子命令"
    )
    
    # config show
    config_show_parser = config_subparsers.add_parser(
        "show",
        help="显示当前配置"
    )
    config_show_parser.set_defaults(func="cmd_config_show")
    
    # config reset
    config_reset_parser = config_subparsers.add_parser(
        "reset",
        help="重置为默认配置"
    )
    config_reset_parser.add_argument(
        "-y", "--yes",
        action="store_true",
        help="跳过确认提示"
    )
    config_reset_parser.set_defaults(func="cmd_config_reset")
    
    return parser


def main() -> int:
    """
    主函数
    
    Returns:
        int: 退出码
    """
    # 创建参数解析器
    parser = create_parser()
    
    # 解析参数
    args = parser.parse_args()
    
    # 如果没有提供子命令，显示帮助
    if not hasattr(args, "func") or args.command is None:
        parser.print_help()
        return 0
    
    # 创建命令行界面
    shell = SPMShell()
    
    # 调用对应的命令处理函数
    try:
        func = getattr(shell, args.func)
        return func(args)
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
        return 130
    except Exception as e:
        print(f"\nUnexpected error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
