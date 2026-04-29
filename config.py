#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简易命令行包管理器 - 配置管理模块
功能：
- 管理软件源仓库配置
- 管理本地包安装目录
- 源地址切换
- 配置持久化存储
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Any

from core import (
    Result, ok, fail, wrap_exception,
    ErrorCode,
    RepositoryInfo, ConfigSummary
)


class ConfigManager:
    """配置管理器类"""
    
    # 默认配置
    DEFAULT_CONFIG = {
        "repositories": {
            "default": "https://pypi.org/simple/",
            "aliyun": "https://mirrors.aliyun.com/pypi/simple/",
            "tuna": "https://pypi.tuna.tsinghua.edu.cn/simple/",
            "douban": "https://pypi.douban.com/simple/"
        },
        "current_repo": "default",
        "install_dir": "",  # 留空表示使用用户家目录下的 .spm_packages
        "cache_dir": "",     # 缓存目录
        "log_dir": ""        # 日志目录
    }
    
    def __init__(self, config_path: Optional[str] = None):
        """
        初始化配置管理器
        
        Args:
            config_path: 配置文件路径，默认为项目目录下的 .spm/config.json
        """
        if config_path is None:
            # 默认配置路径：项目目录/.spm/config.json
            # 获取当前脚本所在目录作为项目目录
            import inspect
            # 获取调用者的文件路径，或使用当前文件的父目录
            try:
                # 尝试获取主模块的目录
                import sys
                if hasattr(sys.modules['__main__'], '__file__'):
                    main_file = Path(sys.modules['__main__'].__file__)
                    project_dir = main_file.parent
                else:
                    # 如果无法获取主模块，使用当前文件的父目录
                    project_dir = Path(__file__).parent
            except Exception:
                # 回退到当前工作目录
                project_dir = Path.cwd()
            
            self.config_dir = project_dir / ".spm"
            self.config_path = self.config_dir / "config.json"
        else:
            self.config_path = Path(config_path)
            self.config_dir = self.config_path.parent
        
        # 确保配置目录存在
        self.config_dir.mkdir(parents=True, exist_ok=True)
        
        # 加载配置
        self.config = self._load_config()
        
        # 初始化各个目录
        self._init_directories()
    
    def _load_config(self) -> Dict:
        """
        加载配置文件，如果不存在则创建默认配置
        
        Returns:
            Dict: 配置字典
        """
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    # 合并默认配置，确保缺失的键有默认值
                    return {**self.DEFAULT_CONFIG, **config}
            except (json.JSONDecodeError, IOError):
                # 如果文件损坏或读取失败，使用默认配置
                return self.DEFAULT_CONFIG.copy()
        else:
            # 创建默认配置文件
            config = self.DEFAULT_CONFIG.copy()
            self._save_config(config)
            return config
    
    def _save_config(self, config: Optional[Dict] = None) -> bool:
        """
        保存配置到文件
        
        Args:
            config: 要保存的配置，None 则保存当前配置
            
        Returns:
            bool: 是否保存成功
        """
        if config is None:
            config = self.config
        
        try:
            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=4, ensure_ascii=False)
            return True
        except IOError:
            return False
    
    def _init_directories(self):
        """初始化各个必要的目录"""
        # 安装目录
        if not self.config.get("install_dir"):
            # 默认安装到用户目录下的 .spm_packages
            self.config["install_dir"] = str(self.config_dir / "packages")
        
        # 缓存目录
        if not self.config.get("cache_dir"):
            self.config["cache_dir"] = str(self.config_dir / "cache")
        
        # 日志目录
        if not self.config.get("log_dir"):
            self.config["log_dir"] = str(self.config_dir / "logs")
        
        # 创建目录
        Path(self.config["install_dir"]).mkdir(parents=True, exist_ok=True)
        Path(self.config["cache_dir"]).mkdir(parents=True, exist_ok=True)
        Path(self.config["log_dir"]).mkdir(parents=True, exist_ok=True)
        
        # 保存配置
        self._save_config()
    
    @property
    def current_repo(self) -> str:
        """
        获取当前使用的软件源名称
        
        Returns:
            str: 当前源名称
        """
        return self.config.get("current_repo", "default")
    
    @property
    def current_repo_url(self) -> str:
        """
        获取当前使用的软件源 URL
        
        Returns:
            str: 当前源 URL
        """
        repo_name = self.current_repo
        return self.config["repositories"].get(repo_name, self.DEFAULT_CONFIG["repositories"]["default"])
    
    @property
    def install_dir(self) -> str:
        """
        获取安装目录路径
        
        Returns:
            str: 安装目录路径
        """
        return self.config.get("install_dir", "")
    
    @property
    def cache_dir(self) -> str:
        """
        获取缓存目录路径
        
        Returns:
            str: 缓存目录路径
        """
        return self.config.get("cache_dir", "")
    
    @property
    def log_dir(self) -> str:
        """
        获取日志目录路径
        
        Returns:
            str: 日志目录路径
        """
        return self.config.get("log_dir", "")
    
    def list_repositories(self) -> Dict[str, str]:
        """
        列出所有可用的软件源
        
        Returns:
            Dict[str, str]: 源名称到 URL 的映射
        """
        return self.config.get("repositories", {}).copy()
    
    def add_repository(self, name: str, url: str) -> bool:
        """
        添加新的软件源
        
        Args:
            name: 源名称
            url: 源 URL
            
        Returns:
            bool: 是否添加成功
        """
        if not name or not url:
            return False
        
        self.config["repositories"][name] = url
        return self._save_config()
    
    def remove_repository(self, name: str) -> bool:
        """
        移除软件源
        
        Args:
            name: 源名称
            
        Returns:
            bool: 是否移除成功
        """
        # 不能移除默认源和当前使用的源
        if name == "default" or name == self.current_repo:
            return False
        
        if name in self.config["repositories"]:
            del self.config["repositories"][name]
            return self._save_config()
        
        return False
    
    def switch_repository(self, name: str) -> bool:
        """
        切换到指定的软件源
        
        Args:
            name: 源名称
            
        Returns:
            bool: 是否切换成功
        """
        if name not in self.config["repositories"]:
            return False
        
        self.config["current_repo"] = name
        return self._save_config()
    
    def set_install_dir(self, path: str) -> bool:
        """
        设置安装目录
        
        Args:
            path: 目录路径
            
        Returns:
            bool: 是否设置成功
        """
        try:
            dir_path = Path(path)
            dir_path.mkdir(parents=True, exist_ok=True)
            self.config["install_dir"] = str(dir_path.resolve())
            return self._save_config()
        except Exception:
            return False
    
    def get_config(self) -> Dict:
        """
        获取完整配置字典
        
        Returns:
            Dict: 配置字典
        """
        return self.config.copy()
    
    def reset_default(self) -> bool:
        """
        重置为默认配置（旧 API，保留向后兼容）
        
        新代码应使用 reset_default_safe()
        
        Returns:
            bool: 是否重置成功
        """
        self.config = self.DEFAULT_CONFIG.copy()
        self._init_directories()
        return self._save_config()
    
    def get_config_summary(self) -> ConfigSummary:
        """
        获取配置摘要（解耦配置模块内部实现）
        
        调用方无需知道配置模块的内部结构，只需使用返回的 ConfigSummary
        
        Returns:
            ConfigSummary: 配置摘要对象
        """
        current_repo = self.current_repo
        repos = self.list_repositories()
        
        repository_list = []
        for name, url in repos.items():
            repository_list.append(RepositoryInfo(
                name=name,
                url=url,
                is_active=(name == current_repo)
            ))
        
        return ConfigSummary(
            config_directory=str(self.config_dir),
            install_directory=self.install_dir,
            cache_directory=self.cache_dir,
            log_directory=self.log_dir,
            current_repository=current_repo,
            repositories=repository_list
        )
    
    def add_repository_safe(self, name: str, url: str) -> Result[RepositoryInfo]:
        """
        添加新的软件源（新 API，返回标准 Result 对象）
        
        Args:
            name: 源名称
            url: 源 URL
            
        Returns:
            Result[RepositoryInfo]: 包含添加的仓库信息或错误信息
        """
        if not name or not name.strip():
            return fail(
                code=ErrorCode.INVALID_ARGUMENT,
                message="Repository name cannot be empty.",
                details={"name": name}
            )
        
        if not url or not url.strip():
            return fail(
                code=ErrorCode.INVALID_ARGUMENT,
                message="Repository URL cannot be empty.",
                details={"url": url}
            )
        
        name = name.strip()
        url = url.strip()
        
        if name in self.config["repositories"]:
            return fail(
                code=ErrorCode.ALREADY_EXISTS,
                message=f"Repository '{name}' already exists.",
                details={"name": name, "existing_url": self.config["repositories"][name]}
            )
        
        self.config["repositories"][name] = url
        
        if not self._save_config():
            return fail(
                code=ErrorCode.IO_ERROR,
                message="Failed to save configuration file.",
                details={"config_path": str(self.config_path)}
            )
        
        return ok(RepositoryInfo(
            name=name,
            url=url,
            is_active=False
        ))
    
    def remove_repository_safe(self, name: str) -> Result[RepositoryInfo]:
        """
        移除软件源（新 API，返回标准 Result 对象）
        
        Args:
            name: 源名称
            
        Returns:
            Result[RepositoryInfo]: 包含移除的仓库信息或错误信息
        """
        if not name or not name.strip():
            return fail(
                code=ErrorCode.INVALID_ARGUMENT,
                message="Repository name cannot be empty.",
                details={"name": name}
            )
        
        name = name.strip()
        
        if name == "default":
            return fail(
                code=ErrorCode.PERMISSION_DENIED,
                message="Cannot remove the default repository.",
                details={"name": name}
            )
        
        if name == self.current_repo:
            return fail(
                code=ErrorCode.PERMISSION_DENIED,
                message=f"Cannot remove currently active repository '{name}'.",
                details={"name": name, "current_repo": self.current_repo}
            )
        
        if name not in self.config["repositories"]:
            return fail(
                code=ErrorCode.REPOSITORY_NOT_FOUND,
                message=f"Repository '{name}' not found.",
                details={"name": name}
            )
        
        removed_url = self.config["repositories"][name]
        del self.config["repositories"][name]
        
        if not self._save_config():
            self.config["repositories"][name] = removed_url
            return fail(
                code=ErrorCode.IO_ERROR,
                message="Failed to save configuration file.",
                details={"config_path": str(self.config_path)}
            )
        
        return ok(RepositoryInfo(
            name=name,
            url=removed_url,
            is_active=False
        ))
    
    def switch_repository_safe(self, name: str) -> Result[RepositoryInfo]:
        """
        切换到指定的软件源（新 API，返回标准 Result 对象）
        
        Args:
            name: 源名称
            
        Returns:
            Result[RepositoryInfo]: 包含切换后的仓库信息或错误信息
        """
        if not name or not name.strip():
            return fail(
                code=ErrorCode.INVALID_ARGUMENT,
                message="Repository name cannot be empty.",
                details={"name": name}
            )
        
        name = name.strip()
        
        if name not in self.config["repositories"]:
            return fail(
                code=ErrorCode.REPOSITORY_NOT_FOUND,
                message=f"Repository '{name}' not found.",
                details={"name": name}
            )
        
        old_repo = self.current_repo
        
        if name == old_repo:
            return ok(RepositoryInfo(
                name=name,
                url=self.config["repositories"][name],
                is_active=True
            ))
        
        self.config["current_repo"] = name
        
        if not self._save_config():
            self.config["current_repo"] = old_repo
            return fail(
                code=ErrorCode.IO_ERROR,
                message="Failed to save configuration file.",
                details={"config_path": str(self.config_path)}
            )
        
        return ok(RepositoryInfo(
            name=name,
            url=self.config["repositories"][name],
            is_active=True
        ))
    
    def reset_default_safe(self) -> Result[ConfigSummary]:
        """
        重置为默认配置（新 API，返回标准 Result 对象）
        
        解耦配置模块内部实现，调用方只需处理返回的 Result
        
        Returns:
            Result[ConfigSummary]: 包含重置后的配置摘要或错误信息
        """
        old_config = self.config.copy()
        
        self.config = self.DEFAULT_CONFIG.copy()
        self._init_directories()
        
        if not self._save_config():
            self.config = old_config
            return fail(
                code=ErrorCode.IO_ERROR,
                message="Failed to save configuration file after reset.",
                details={"config_path": str(self.config_path)}
            )
        
        return ok(self.get_config_summary())


# 单例模式的配置管理器实例
_config_instance: Optional[ConfigManager] = None


def get_config() -> ConfigManager:
    """
    获取全局配置管理器实例（单例模式）
    
    Returns:
        ConfigManager: 配置管理器实例
    """
    global _config_instance
    if _config_instance is None:
        _config_instance = ConfigManager()
    return _config_instance
