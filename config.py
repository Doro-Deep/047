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
from typing import Dict, List, Optional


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
        重置为默认配置
        
        Returns:
            bool: 是否重置成功
        """
        self.config = self.DEFAULT_CONFIG.copy()
        self._init_directories()  # 重新初始化目录
        return self._save_config()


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
