#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简易命令行包管理器 - 核心包管理模块
功能：
- 本地包安装、卸载、升级
- 依赖自动补齐安装
- 已安装包列表管理
- 安装日志记录
- 故障回滚机制

重构说明：
- 使用统一的 Result 类作为返回值
- 使用标准数据结构替代松散字典
- 统一的异常处理
- 解耦与调用方的依赖
"""

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass, asdict

# 导入核心模块的统一类型
from core import (
    Result,
    ErrorCode,
    ErrorInfo,
    PackageDetail,
    PackageStatus,
    OperationResult,
    ok,
    fail,
    wrap_exception
)

from config import ConfigManager, get_config
from logger import PackageLogger, OperationType, OperationStatus, OperationRecord
from repository import RepositoryManager, get_repository_manager
from dependency_resolver import (
    DependencyResolver,
    Dependency,
    DependencyParser,
    VersionParser,
    ResolvedPackage,
    PackageInfo,
    get_default_resolver,
    ResolutionError
)


@dataclass
class InstalledPackage:
    """已安装包信息"""
    name: str
    version: str
    install_time: str
    location: str
    dependencies: List[str]
    required_by: List[str]
    metadata: Dict[str, Any]


class PackageManagerError(Exception):
    """包管理器错误（保留向后兼容）"""
    pass


class InstallationError(PackageManagerError):
    """安装错误"""
    pass


class UninstallationError(PackageManagerError):
    """卸载错误"""
    pass


class RollbackError(PackageManagerError):
    """回滚错误"""
    pass


class InstalledPackagesDatabase:
    """已安装包数据库"""
    
    def __init__(self, db_path: str):
        """
        初始化已安装包数据库
        
        Args:
            db_path: 数据库文件路径
        """
        self.db_path = Path(db_path)
        self.db_dir = self.db_path.parent
        self.db_dir.mkdir(parents=True, exist_ok=True)
        
        # 加载数据库
        self.packages: Dict[str, InstalledPackage] = self._load_database()
    
    def _load_database(self) -> Dict[str, InstalledPackage]:
        """
        从文件加载数据库
        
        Returns:
            Dict[str, InstalledPackage]: 包名到包信息的映射
        """
        if not self.db_path.exists():
            return {}
        
        try:
            with open(self.db_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            packages = {}
            for name, pkg_data in data.items():
                packages[name] = InstalledPackage(
                    name=pkg_data["name"],
                    version=pkg_data["version"],
                    install_time=pkg_data["install_time"],
                    location=pkg_data["location"],
                    dependencies=pkg_data.get("dependencies", []),
                    required_by=pkg_data.get("required_by", []),
                    metadata=pkg_data.get("metadata", {})
                )
            
            return packages
            
        except (json.JSONDecodeError, IOError, KeyError):
            return {}
    
    def _save_database(self) -> bool:
        """
        保存数据库到文件
        
        Returns:
            bool: 是否保存成功
        """
        try:
            data = {}
            for name, pkg in self.packages.items():
                data[name] = asdict(pkg)
            
            with open(self.db_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            
            return True
        except IOError:
            return False
    
    def add_package(self, package: InstalledPackage) -> bool:
        """
        添加已安装包
        
        Args:
            package: 包信息
            
        Returns:
            bool: 是否添加成功
        """
        self.packages[package.name] = package
        return self._save_database()
    
    def remove_package(self, name: str) -> bool:
        """
        移除已安装包
        
        Args:
            name: 包名
            
        Returns:
            bool: 是否移除成功
        """
        if name in self.packages:
            del self.packages[name]
            return self._save_database()
        return False
    
    def get_package(self, name: str) -> Optional[InstalledPackage]:
        """
        获取已安装包信息
        
        Args:
            name: 包名
            
        Returns:
            Optional[InstalledPackage]: 包信息，不存在返回 None
        """
        return self.packages.get(name)
    
    def list_packages(self) -> List[InstalledPackage]:
        """
        列出所有已安装包
        
        Returns:
            List[InstalledPackage]: 包列表
        """
        return list(self.packages.values())
    
    def update_package(self, name: str, **kwargs) -> bool:
        """
        更新包信息
        
        Args:
            name: 包名
            **kwargs: 要更新的字段
            
        Returns:
            bool: 是否更新成功
        """
        if name not in self.packages:
            return False
        
        pkg = self.packages[name]
        
        for key, value in kwargs.items():
            if hasattr(pkg, key):
                setattr(pkg, key, value)
        
        return self._save_database()
    
    def is_installed(self, name: str) -> bool:
        """
        检查包是否已安装
        
        Args:
            name: 包名
            
        Returns:
            bool: 是否已安装
        """
        return name in self.packages
    
    def get_dependents(self, name: str) -> List[str]:
        """
        获取依赖于指定包的所有包
        
        Args:
            name: 包名
            
        Returns:
            List[str]: 依赖包列表
        """
        dependents = []
        for pkg_name, pkg in self.packages.items():
            if name in pkg.dependencies:
                dependents.append(pkg_name)
        return dependents


class PackageManager:
    """核心包管理器
    
    新版本特性：
    1. 所有公共方法返回统一的 Result 对象
    2. 使用标准数据结构 PackageDetail、OperationResult
    3. 统一的错误码和错误处理
    4. 保持向后兼容的旧方法
    """
    
    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        repo_manager: Optional[RepositoryManager] = None,
        logger: Optional[PackageLogger] = None
    ):
        """
        初始化包管理器
        
        Args:
            config: 配置管理器
            repo_manager: 仓库管理器
            logger: 日志管理器
        """
        self.config = config or get_config()
        self.repo_manager = repo_manager or get_repository_manager()
        self.logger = logger or PackageLogger(self.config.log_dir)
        
        # 安装目录
        self.install_dir = Path(self.config.install_dir)
        self.install_dir.mkdir(parents=True, exist_ok=True)
        
        # 已安装包数据库
        db_path = self.config.config_dir / "installed.json"
        self.db = InstalledPackagesDatabase(str(db_path))
        
        # 依赖解析器
        self.resolver = get_default_resolver()
    
    def _get_installed_versions(self) -> Dict[str, str]:
        """
        获取已安装包的版本映射
        
        Returns:
            Dict[str, str]: 包名 -> 版本
        """
        return {
            pkg.name: pkg.version
            for pkg in self.db.list_packages()
        }
    
    def _install_package_files(
        self,
        package_name: str,
        version: str,
        resolved_deps: List[ResolvedPackage]
    ) -> Result[None]:
        """
        安装包文件（模拟实现）
        
        Args:
            package_name: 包名
            version: 版本
            resolved_deps: 已解析的依赖列表
            
        Returns:
            Result[None]: 操作结果
        """
        try:
            # 模拟安装过程
            # 创建包目录
            pkg_dir = self.install_dir / package_name
            pkg_dir.mkdir(parents=True, exist_ok=True)
            
            # 创建版本标记文件
            version_file = pkg_dir / "VERSION"
            version_file.write_text(version, encoding='utf-8')
            
            # 创建元数据文件
            metadata = {
                "name": package_name,
                "version": version,
                "install_time": datetime.now().isoformat(),
                "dependencies": [
                    f"{dep.name}=={dep.version}"
                    for dep in resolved_deps
                    if dep.name != package_name
                ]
            }
            
            metadata_file = pkg_dir / "metadata.json"
            with open(metadata_file, 'w', encoding='utf-8') as f:
                json.dump(metadata, f, indent=2, ensure_ascii=False)
            
            return ok(None)
            
        except Exception as e:
            return wrap_exception(e, ErrorCode.IO_ERROR)
    
    def _update_dependency_relationships(
        self,
        installed_pkg: InstalledPackage,
        operation: str
    ):
        """
        更新依赖关系
        
        Args:
            installed_pkg: 已安装包信息
            operation: 操作类型 ('install' 或 'uninstall')
        """
        if operation == "install":
            # 更新被依赖包的 required_by 列表
            for dep_name in installed_pkg.dependencies:
                dep_pkg = self.db.get_package(dep_name)
                if dep_pkg:
                    if installed_pkg.name not in dep_pkg.required_by:
                        dep_pkg.required_by.append(installed_pkg.name)
                        self.db.update_package(dep_name, required_by=dep_pkg.required_by)
        
        elif operation == "uninstall":
            # 更新被依赖包的 required_by 列表
            for dep_name in installed_pkg.dependencies:
                dep_pkg = self.db.get_package(dep_name)
                if dep_pkg:
                    if installed_pkg.name in dep_pkg.required_by:
                        dep_pkg.required_by.remove(installed_pkg.name)
                        self.db.update_package(dep_name, required_by=dep_pkg.required_by)
    
    # ==================== 新 API（返回 Result 对象）====================
    
    def install_package(
        self,
        package_spec: str,
        upgrade: bool = False,
        force: bool = False,
        no_deps: bool = False
    ) -> Result[OperationResult]:
        """
        安装包（新 API，返回统一的 Result 对象）
        
        Args:
            package_spec: 包规格，如 "requests" 或 "requests>=2.25.0"
            upgrade: 是否升级已安装的包
            force: 是否强制安装
            no_deps: 是否跳过依赖安装
            
        Returns:
            Result[OperationResult]: 操作结果
        """
        # 解析包规格
        try:
            dependency = DependencyParser.parse(package_spec)
        except ValueError as e:
            return fail(
                code=ErrorCode.INVALID_ARGUMENT,
                message=f"Invalid package specification: {e}",
                details={"spec": package_spec}
            )
        
        package_name = dependency.package_name
        
        # 检查是否已安装
        installed = self.db.get_package(package_name)
        
        if installed and not upgrade and not force:
            return fail(
                code=ErrorCode.PACKAGE_ALREADY_INSTALLED,
                message=f"Package '{package_name}' is already installed (version {installed.version}). Use --upgrade to upgrade.",
                details={"current_version": installed.version}
            )
        
        # 创建操作记录
        record = self.logger.create_operation(
            op_type=OperationType.UPGRADE if (upgrade and installed) else OperationType.INSTALL,
            package_name=package_name,
            version="unknown",
            details={
                "spec": package_spec,
                "upgrade": upgrade,
                "force": force,
                "no_deps": no_deps
            }
        )
        
        self.logger.update_operation_status(record.id, OperationStatus.IN_PROGRESS)
        
        try:
            # 解析依赖
            resolved = self._resolve_dependencies(
                dependency, package_spec, no_deps, force, record
            )
            
            if isinstance(resolved, Result) and resolved.is_failure:
                return resolved  # type: ignore
            
            # 此时 resolved 是 List[ResolvedPackage]
            resolved_list: List[ResolvedPackage] = resolved  # type: ignore
            
            # 筛选出需要实际安装的包
            to_install = self._filter_packages_to_install(resolved_list, upgrade, force)
            
            if not to_install:
                self.logger.update_operation_status(record.id, OperationStatus.COMPLETED)
                return ok(OperationResult(
                    success=True,
                    operation_type="install",
                    message="All packages are already up-to-date.",
                    package_name=package_name,
                    operation_id=record.id
                ))
            
            # 更新操作记录的版本信息
            target_pkg = next((p for p in resolved_list if p.name == package_name), None)
            target_version = target_pkg.version if target_pkg else "unknown"
            record.version = target_version
            
            # 安装前备份（用于回滚）
            backup_info = self._backup_before_install(to_install, record)
            
            # 记录回滚信息
            rollback_info = {
                "backup_info": backup_info,
                "installed_versions": self._get_installed_versions().copy(),
                "packages_to_install": [
                    {"name": pkg.name, "version": pkg.version}
                    for pkg in to_install
                ]
            }
            
            self.logger.update_operation_status(
                record.id,
                OperationStatus.IN_PROGRESS,
                rollback_info=rollback_info
            )
            
            # 执行安装
            install_result = self._perform_installation(
                to_install, resolved_list, record, package_name
            )
            
            return install_result
            
        except Exception as e:
            error_msg = f"Unexpected error during installation: {str(e)}"
            self.logger.log_error(error_msg, e)
            
            self.logger.update_operation_status(
                record.id,
                OperationStatus.FAILED,
                error_message=error_msg
            )
            
            # 尝试回滚
            try:
                self._rollback_operation(record)
                error_msg += "\nRolled back changes."
            except Exception:
                pass
            
            return Result.from_exception(e, ErrorCode.INSTALLATION_FAILED, error_msg)
    
    def _resolve_dependencies(
        self,
        dependency: Dependency,
        package_spec: str,
        no_deps: bool,
        force: bool,
        record: OperationRecord
    ):
        """
        解析依赖
        
        Args:
            dependency: 依赖对象
            package_spec: 包规格
            no_deps: 是否跳过依赖
            force: 是否强制
            record: 操作记录
            
        Returns:
            解析结果列表或 Result 错误
        """
        package_name = dependency.package_name
        
        if not no_deps:
            self.logger.log_info(f"Resolving dependencies for {package_spec}...")
            
            installed_versions = self._get_installed_versions()
            
            try:
                resolved = self.resolver.resolve(
                    dependencies=[dependency],
                    installed_packages=installed_versions if not force else {}
                )
            except ResolutionError as e:
                self.logger.update_operation_status(
                    record.id,
                    OperationStatus.FAILED,
                    error_message=str(e)
                )
                return fail(
                    code=ErrorCode.DEPENDENCY_RESOLUTION_FAILED,
                    message=f"Dependency resolution failed: {e}",
                    details={"package": package_name}
                )
            
            self.logger.log_info(f"Resolved {len(resolved)} package(s) for installation")
            return resolved
        else:
            # 不安装依赖，只处理目标包
            # 获取可用版本
            available_versions = self.repo_manager.get_available_versions(package_name)
            
            if not available_versions:
                error_msg = f"Package '{package_name}' not found in repository"
                self.logger.update_operation_status(
                    record.id,
                    OperationStatus.FAILED,
                    error_message=error_msg
                )
                return fail(
                    code=ErrorCode.PACKAGE_NOT_FOUND,
                    message=error_msg,
                    details={"package": package_name}
                )
            
            # 找到满足约束的版本
            from dependency_resolver import ConstraintChecker
            selected_version = None
            for version in available_versions:
                if ConstraintChecker.check_all(version, dependency.constraints):
                    selected_version = version
                    break
            
            if selected_version is None:
                error_msg = f"No matching version found for {package_spec}"
                self.logger.update_operation_status(
                    record.id,
                    OperationStatus.FAILED,
                    error_message=error_msg
                )
                return fail(
                    code=ErrorCode.VERSION_NOT_FOUND,
                    message=error_msg,
                    details={
                        "package": package_name,
                        "available_versions": available_versions
                    }
                )
            
            return [ResolvedPackage(
                name=package_name,
                version=selected_version,
                required_by=[("<root>", package_spec)],
                depth=0
            )]
    
    def _filter_packages_to_install(
        self,
        resolved: List[ResolvedPackage],
        upgrade: bool,
        force: bool
    ) -> List[ResolvedPackage]:
        """
        筛选出需要实际安装的包
        
        Args:
            resolved: 已解析的包列表
            upgrade: 是否升级模式
            force: 是否强制
            
        Returns:
            List[ResolvedPackage]: 需要安装的包列表
        """
        to_install = []
        for pkg in resolved:
            # 检查是否已安装相同版本（除非强制安装或升级）
            existing = self.db.get_package(pkg.name)
            
            if existing:
                if force:
                    # 强制重新安装
                    to_install.append(pkg)
                elif upgrade:
                    # 检查版本是否需要升级
                    if VersionParser.compare(pkg.version, existing.version) > 0:
                        to_install.append(pkg)
                    # 否则不需要安装
                elif pkg.version != existing.version:
                    # 版本不同但不是升级模式，需要安装
                    to_install.append(pkg)
            else:
                # 未安装，需要安装
                to_install.append(pkg)
        
        return to_install
    
    def _backup_before_install(
        self,
        to_install: List[ResolvedPackage],
        record: OperationRecord
    ) -> Dict[str, Any]:
        """
        安装前备份
        
        Args:
            to_install: 要安装的包列表
            record: 操作记录
            
        Returns:
            Dict[str, Any]: 备份信息
        """
        backup_info = {}
        for pkg in to_install:
            existing = self.db.get_package(pkg.name)
            if existing:
                # 备份已安装的包
                pkg_dir = self.install_dir / pkg.name
                if pkg_dir.exists():
                    backup_path = self.logger.backup_package(str(pkg_dir), record.id)
                    if backup_path:
                        backup_info[pkg.name] = {
                            "backup_path": backup_path,
                            "old_version": existing.version
                        }
        return backup_info
    
    def _perform_installation(
        self,
        to_install: List[ResolvedPackage],
        resolved: List[ResolvedPackage],
        record: OperationRecord,
        package_name: str
    ) -> Result[OperationResult]:
        """
        执行安装
        
        Args:
            to_install: 要安装的包列表
            resolved: 所有已解析的包
            record: 操作记录
            package_name: 目标包名
            
        Returns:
            Result[OperationResult]: 安装结果
        """
        installed_successfully = []
        install_errors = []
        affected_packages = []
        
        for pkg in to_install:
            self.logger.log_info(f"Installing {pkg.name}=={pkg.version}...")
            affected_packages.append(pkg.name)
            
            # 安装文件
            result = self._install_package_files(
                pkg.name,
                pkg.version,
                resolved
            )
            
            if result.is_failure:
                install_errors.append(f"{pkg.name}: {result.error.message if result.error else 'Unknown error'}")
                continue
            
            # 获取包信息
            pkg_info = self.repo_manager.get_package_info(pkg.name, pkg.version)
            
            # 准备依赖列表
            deps = []
            if pkg_info:
                deps = [dep.package_name for dep in pkg_info.dependencies]
            else:
                # 从解析结果获取
                deps = [
                    p.name
                    for p in resolved
                    if p.name != pkg.name and p != pkg
                ]
            
            # 创建已安装包记录
            installed_pkg = InstalledPackage(
                name=pkg.name,
                version=pkg.version,
                install_time=datetime.now().isoformat(),
                location=str(self.install_dir / pkg.name),
                dependencies=deps,
                required_by=[],
                metadata={
                    "installed_via": "spm",
                    "operation_id": record.id
                }
            )
            
            # 更新数据库
            self.db.add_package(installed_pkg)
            
            # 更新依赖关系
            self._update_dependency_relationships(installed_pkg, "install")
            
            installed_successfully.append(pkg)
        
        # 检查是否有错误
        if install_errors:
            error_msg = "Installation failed for some packages:\n  " + "\n  ".join(install_errors)
            
            self.logger.update_operation_status(
                record.id,
                OperationStatus.FAILED,
                error_message=error_msg
            )
            
            # 尝试回滚
            try:
                self._rollback_operation(record)
                error_msg += "\nRolled back changes."
            except RollbackError as e:
                error_msg += f"\nRollback failed: {e}"
            
            return fail(
                code=ErrorCode.INSTALLATION_FAILED,
                message=error_msg,
                details={
                    "successful": [p.name for p in installed_successfully],
                    "failed": install_errors
                }
            )
        
        # 安装成功
        target_pkg = next((p for p in installed_successfully if p.name == package_name), None)
        target_version = target_pkg.version if target_pkg else "unknown"
        
        success_msg = f"Successfully installed {len(installed_successfully)} package(s):\n"
        success_msg += "\n".join(f"  - {pkg.name}=={pkg.version}" for pkg in installed_successfully)
        
        self.logger.update_operation_status(record.id, OperationStatus.COMPLETED)
        self.logger.log_info(success_msg)
        
        return ok(OperationResult(
            success=True,
            operation_type="install",
            message=success_msg,
            package_name=package_name,
            package_version=target_version,
            affected_packages=affected_packages,
            operation_id=record.id
        ))
    
    def uninstall_package(
        self,
        package_name: str,
        force: bool = False,
        remove_deps: bool = False
    ) -> Result[OperationResult]:
        """
        卸载包（新 API）
        
        Args:
            package_name: 包名
            force: 是否强制卸载
            remove_deps: 是否同时卸载不再需要的依赖
            
        Returns:
            Result[OperationResult]: 操作结果
        """
        # 检查是否已安装
        installed = self.db.get_package(package_name)
        
        if not installed:
            return fail(
                code=ErrorCode.PACKAGE_NOT_INSTALLED,
                message=f"Package '{package_name}' is not installed.",
                details={"package": package_name}
            )
        
        # 检查是否有其他包依赖它
        dependents = self.db.get_dependents(package_name)
        
        if dependents and not force:
            dep_str = ", ".join(dependents)
            return fail(
                code=ErrorCode.PERMISSION_DENIED,
                message=f"Cannot uninstall '{package_name}': it is required by {dep_str}. Use --force to uninstall anyway.",
                details={"dependents": dependents}
            )
        
        # 创建操作记录
        record = self.logger.create_operation(
            op_type=OperationType.UNINSTALL,
            package_name=package_name,
            version=installed.version,
            details={
                "force": force,
                "remove_deps": remove_deps
            }
        )
        
        self.logger.update_operation_status(record.id, OperationStatus.IN_PROGRESS)
        
        try:
            # 确定要卸载的包
            to_uninstall = [package_name]
            affected_packages = [package_name]
            
            if remove_deps:
                # 找出不再被任何其他包需要的依赖
                for dep_name in installed.dependencies:
                    dep_pkg = self.db.get_package(dep_name)
                    if dep_pkg:
                        # 检查是否只有当前包依赖它
                        new_dependents = [
                            d for d in dep_pkg.required_by if d != package_name
                        ]
                        if not new_dependents:
                            to_uninstall.append(dep_name)
                            affected_packages.append(dep_name)
            
            # 卸载前备份
            backup_info = {}
            for name in to_uninstall:
                pkg = self.db.get_package(name)
                if pkg:
                    pkg_dir = Path(pkg.location)
                    if pkg_dir.exists():
                        backup_path = self.logger.backup_package(str(pkg_dir), record.id)
                        if backup_path:
                            backup_info[name] = {
                                "backup_path": backup_path,
                                "version": pkg.version,
                                "location": pkg.location
                            }
            
            # 记录回滚信息
            rollback_info = {
                "backup_info": backup_info,
                "installed_versions": self._get_installed_versions().copy(),
                "packages_to_uninstall": to_uninstall.copy()
            }
            
            self.logger.update_operation_status(
                record.id,
                OperationStatus.IN_PROGRESS,
                rollback_info=rollback_info
            )
            
            # 执行卸载
            uninstalled = []
            errors = []
            
            # 按逆序卸载（先卸载依赖者，后卸载依赖）
            for name in reversed(to_uninstall):
                self.logger.log_info(f"Uninstalling {name}...")
                
                pkg = self.db.get_package(name)
                if not pkg:
                    continue
                
                try:
                    # 卸载文件
                    pkg_dir = Path(pkg.location)
                    if pkg_dir.exists():
                        shutil.rmtree(pkg_dir)
                    
                    # 更新依赖关系
                    self._update_dependency_relationships(pkg, "uninstall")
                    
                    # 从数据库移除
                    self.db.remove_package(name)
                    
                    uninstalled.append(name)
                    
                except Exception as e:
                    errors.append(f"{name}: {str(e)}")
            
            if errors:
                error_msg = "Uninstallation failed for some packages:\n  " + "\n  ".join(errors)
                
                self.logger.update_operation_status(
                    record.id,
                    OperationStatus.FAILED,
                    error_message=error_msg
                )
                
                return fail(
                    code=ErrorCode.UNINSTALLATION_FAILED,
                    message=error_msg,
                    details={"uninstalled": uninstalled, "errors": errors}
                )
            
            # 卸载成功
            success_msg = f"Successfully uninstalled {len(uninstalled)} package(s):\n"
            success_msg += "\n".join(f"  - {name}" for name in uninstalled)
            
            self.logger.update_operation_status(record.id, OperationStatus.COMPLETED)
            self.logger.log_info(success_msg)
            
            return ok(OperationResult(
                success=True,
                operation_type="uninstall",
                message=success_msg,
                package_name=package_name,
                package_version=installed.version,
                affected_packages=affected_packages,
                operation_id=record.id
            ))
            
        except Exception as e:
            error_msg = f"Unexpected error during uninstallation: {str(e)}"
            self.logger.log_error(error_msg, e)
            
            self.logger.update_operation_status(
                record.id,
                OperationStatus.FAILED,
                error_message=error_msg
            )
            
            return Result.from_exception(e, ErrorCode.UNINSTALLATION_FAILED, error_msg)
    
    def upgrade_package(
        self,
        package_name: str,
        to_version: Optional[str] = None
    ) -> Result[OperationResult]:
        """
        升级包（新 API）
        
        Args:
            package_name: 包名
            to_version: 目标版本（None 表示最新版本）
            
        Returns:
            Result[OperationResult]: 操作结果
        """
        # 检查是否已安装
        installed = self.db.get_package(package_name)
        
        if not installed:
            return fail(
                code=ErrorCode.PACKAGE_NOT_INSTALLED,
                message=f"Package '{package_name}' is not installed.",
                details={"package": package_name}
            )
        
        # 获取可用版本
        available_versions = self.repo_manager.get_available_versions(package_name)
        
        if not available_versions:
            return fail(
                code=ErrorCode.PACKAGE_NOT_FOUND,
                message=f"Package '{package_name}' not found in repository.",
                details={"package": package_name}
            )
        
        # 确定目标版本
        if to_version:
            if to_version not in available_versions:
                return fail(
                    code=ErrorCode.VERSION_NOT_FOUND,
                    message=f"Version '{to_version}' is not available for '{package_name}'.",
                    details={
                        "package": package_name,
                        "requested_version": to_version,
                        "available_versions": available_versions
                    }
                )
            target_version = to_version
        else:
            # 使用最新版本
            target_version = available_versions[0]
        
        # 检查是否需要升级
        if VersionParser.compare(target_version, installed.version) <= 0:
            return fail(
                code=ErrorCode.INVALID_ARGUMENT,
                message=f"Package '{package_name}' is already at version {installed.version}, which is newer than or equal to target version {target_version}.",
                details={
                    "current_version": installed.version,
                    "target_version": target_version
                }
            )
        
        # 使用 install 方法进行升级
        spec = f"{package_name}=={target_version}"
        return self.install_package(spec, upgrade=True)
    
    def get_package_detail(self, package_name: str) -> Result[PackageDetail]:
        """
        获取包详情（新 API，返回标准数据结构）
        
        Args:
            package_name: 包名
            
        Returns:
            Result[PackageDetail]: 包详情结果
        """
        installed = self.db.get_package(package_name)
        
        # 获取仓库中的最新版本
        available_versions = self.repo_manager.get_available_versions(package_name)
        
        if not installed:
            # 尝试从仓库获取信息
            repo_info = self.repo_manager.get_package_info(package_name)
            
            if repo_info:
                latest_version = available_versions[0] if available_versions else repo_info.version
                
                return ok(PackageDetail(
                    name=repo_info.name,
                    latest_version=latest_version,
                    description=repo_info.description,
                    author=repo_info.author,
                    license=repo_info.license,
                    status=PackageStatus.NOT_INSTALLED,
                    dependencies=[str(d) for d in repo_info.dependencies],
                    raw_metadata={"source": "repository"}
                ))
            
            # 包不存在
            return fail(
                code=ErrorCode.PACKAGE_NOT_FOUND,
                message=f"Package '{package_name}' not found.",
                details={"package": package_name}
            )
        
        # 已安装的情况
        latest_version = available_versions[0] if available_versions else installed.version
        
        # 确定状态
        is_outdated = VersionParser.compare(latest_version, installed.version) > 0
        status = PackageStatus.OUTDATED if is_outdated else PackageStatus.INSTALLED
        
        return ok(PackageDetail(
            name=installed.name,
            latest_version=latest_version,
            status=status,
            installed_version=installed.version,
            install_time=installed.install_time,
            location=installed.location,
            dependencies=installed.dependencies,
            required_by=installed.required_by,
            raw_metadata={"source": "installed"}
        ))
    
    def rollback_operation(self, operation_id: Optional[str] = None) -> Result[OperationResult]:
        """
        回滚操作（新 API）
        
        Args:
            operation_id: 操作ID（None 表示最近一次失败的操作）
            
        Returns:
            Result[OperationResult]: 回滚结果
        """
        # 获取操作记录
        if operation_id:
            # 按 ID 查找
            history = self.logger.get_operation_history(limit=100)
            record = next((r for r in history if r.id == operation_id), None)
        else:
            # 获取最近一次失败的操作
            history = self.logger.get_operation_history(limit=10)
            record = next(
                (r for r in history 
                 if r.status in [OperationStatus.FAILED.value, OperationStatus.IN_PROGRESS.value]),
                None
            )
        
        if not record:
            return fail(
                code=ErrorCode.NOT_FOUND,
                message="No operation to rollback.",
                details={"operation_id": operation_id}
            )
        
        try:
            self._rollback_operation(record)
            
            return ok(OperationResult(
                success=True,
                operation_type="rollback",
                message=f"Successfully rolled back operation {record.id}",
                package_name=record.package_name,
                package_version=record.version,
                operation_id=record.id
            ))
            
        except RollbackError as e:
            return fail(
                code=ErrorCode.ROLLBACK_FAILED,
                message=str(e),
                details={"operation_id": record.id}
            )
    
    def _rollback_operation(self, record: OperationRecord) -> None:
        """
        回滚操作（内部方法）
        
        Args:
            record: 操作记录
            
        Raises:
            RollbackError: 回滚失败
        """
        if not record.rollback_info:
            raise RollbackError("No rollback information available")
        
        rollback_info = record.rollback_info
        backup_info = rollback_info.get("backup_info", {})
        
        self.logger.log_info(f"Attempting to rollback operation {record.id}...")
        
        try:
            # 根据操作类型回滚
            if record.type == OperationType.INSTALL.value or record.type == OperationType.UPGRADE.value:
                # 安装/升级操作的回滚
                packages_to_install = rollback_info.get("packages_to_install", [])
                
                for pkg_data in packages_to_install:
                    name = pkg_data["name"]
                    
                    # 检查是否有备份
                    if name in backup_info:
                        # 恢复旧版本
                        backup_path = backup_info[name]["backup_path"]
                        old_version = backup_info[name]["old_version"]
                        
                        self.logger.log_info(f"Restoring {name} to version {old_version}...")
                        
                        # 从备份恢复
                        pkg_dir = self.install_dir / name
                        if pkg_dir.exists():
                            shutil.rmtree(pkg_dir)
                        
                        # 复制备份
                        backup_dir = Path(backup_path)
                        if backup_dir.exists():
                            shutil.copytree(backup_dir, pkg_dir)
                        
                        # 更新数据库
                        self.db.update_package(name, version=old_version)
                    else:
                        # 没有备份，移除这个包
                        self.logger.log_info(f"Removing newly installed package {name}...")
                        
                        pkg = self.db.get_package(name)
                        if pkg:
                            pkg_dir = Path(pkg.location)
                            if pkg_dir.exists():
                                shutil.rmtree(pkg_dir)
                            
                            # 更新依赖关系
                            self._update_dependency_relationships(pkg, "uninstall")
                            
                            # 从数据库移除
                            self.db.remove_package(name)
            
            elif record.type == OperationType.UNINSTALL.value:
                # 卸载操作的回滚：恢复已卸载的包
                packages_to_uninstall = rollback_info.get("packages_to_uninstall", [])
                
                for name in packages_to_uninstall:
                    if name in backup_info:
                        backup_data = backup_info[name]
                        backup_path = backup_data["backup_path"]
                        version = backup_data["version"]
                        
                        self.logger.log_info(f"Restoring {name}=={version}...")
                        
                        # 从备份恢复
                        pkg_dir = Path(backup_data["location"])
                        if not pkg_dir.exists():
                            shutil.copytree(Path(backup_path), pkg_dir)
            
            # 更新操作状态
            self.logger.update_operation_status(record.id, OperationStatus.ROLLED_BACK)
            self.logger.log_info(f"Successfully rolled back operation {record.id}")
            
        except Exception as e:
            raise RollbackError(f"Rollback failed: {e}")
    
    # ==================== 旧 API（保留向后兼容）====================
    
    def install(
        self,
        package_spec: str,
        upgrade: bool = False,
        force: bool = False,
        no_deps: bool = False
    ) -> Tuple[bool, str, Optional[OperationRecord]]:
        """
        安装包（旧 API，保留向后兼容）
        
        Args:
            package_spec: 包规格
            upgrade: 是否升级
            force: 是否强制
            no_deps: 是否跳过依赖
            
        Returns:
            Tuple[bool, str, Optional[OperationRecord]]: 旧格式返回值
        """
        result = self.install_package(package_spec, upgrade, force, no_deps)
        
        if result.is_success and result.data:
            return (True, result.data.message, self._get_record_by_id(result.data.operation_id))
        
        error_msg = result.error.message if result.error else "Unknown error"
        return (False, error_msg, None)
    
    def uninstall(
        self,
        package_name: str,
        force: bool = False,
        remove_deps: bool = False
    ) -> Tuple[bool, str, Optional[OperationRecord]]:
        """
        卸载包（旧 API）
        """
        result = self.uninstall_package(package_name, force, remove_deps)
        
        if result.is_success and result.data:
            return (True, result.data.message, self._get_record_by_id(result.data.operation_id))
        
        error_msg = result.error.message if result.error else "Unknown error"
        return (False, error_msg, None)
    
    def upgrade(
        self,
        package_name: str,
        to_version: Optional[str] = None
    ) -> Tuple[bool, str, Optional[OperationRecord]]:
        """
        升级包（旧 API）
        """
        result = self.upgrade_package(package_name, to_version)
        
        if result.is_success and result.data:
            return (True, result.data.message, self._get_record_by_id(result.data.operation_id))
        
        error_msg = result.error.message if result.error else "Unknown error"
        return (False, error_msg, None)
    
    def show_package(self, package_name: str) -> Optional[Dict[str, Any]]:
        """
        显示包详情（旧 API，返回字典）
        
        保留此方法是为了向后兼容，新代码应使用 get_package_detail
        """
        result = self.get_package_detail(package_name)
        
        if result.is_success and result.data:
            # 转换为旧格式字典
            return result.data.to_display_dict()
        
        return None
    
    def rollback(self, operation_id: Optional[str] = None) -> Tuple[bool, str]:
        """
        回滚操作（旧 API）
        """
        result = self.rollback_operation(operation_id)
        
        if result.is_success and result.data:
            return (True, result.data.message)
        
        error_msg = result.error.message if result.error else "Unknown error"
        return (False, error_msg)
    
    def _get_record_by_id(self, operation_id: Optional[str]) -> Optional[OperationRecord]:
        """
        根据 ID 获取操作记录
        
        Args:
            operation_id: 操作ID
            
        Returns:
            Optional[OperationRecord]: 操作记录
        """
        if not operation_id:
            return None
        
        history = self.logger.get_operation_history(limit=100)
        return next((r for r in history if r.id == operation_id), None)
    
    # ==================== 其他方法 ====================
    
    def list_installed(self) -> List[InstalledPackage]:
        """
        列出所有已安装的包
        
        Returns:
            List[InstalledPackage]: 已安装包列表
        """
        return self.db.list_packages()
    
    def get_operation_history(
        self,
        package_name: Optional[str] = None,
        limit: int = 20
    ) -> List[OperationRecord]:
        """
        获取操作历史
        
        Args:
            package_name: 按包名过滤（可选）
            limit: 返回记录数量限制
            
        Returns:
            List[OperationRecord]: 操作记录列表
        """
        return self.logger.get_operation_history(
            package_name=package_name,
            limit=limit
        )


# 全局包管理器实例
_pkg_manager_instance: Optional[PackageManager] = None


def get_package_manager() -> PackageManager:
    """
    获取全局包管理器实例（单例模式）
    
    Returns:
        PackageManager: 包管理器实例
    """
    global _pkg_manager_instance
    if _pkg_manager_instance is None:
        _pkg_manager_instance = PackageManager()
    return _pkg_manager_instance
