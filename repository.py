#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简易命令行包管理器 - 仓库管理模块
功能：
- 软件源仓库管理
- 在线检索第三方模块
- 包信息获取
- 源地址切换
- 与 PyPI 兼容的接口
"""

import json
import re
import urllib.request
import urllib.error
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from urllib.parse import urljoin, urlencode

from config import ConfigManager, get_config
from core import (
    Result, ok, fail,
    ErrorCode,
    RepositoryInfo, ConfigSummary
)
from dependency_resolver import (
    PackageInfo,
    Dependency,
    DependencyParser,
    VersionParser,
    PackageRepository
)


@dataclass
class RepositoryConfig:
    """仓库配置类"""
    name: str
    url: str
    api_url: Optional[str] = None
    search_url: Optional[str] = None
    type: str = "pypi"  # pypi, simple, custom
    
    def __post_init__(self):
        """初始化后处理，补全缺失的 URL"""
        if self.api_url is None:
            # PyPI API 默认路径
            self.api_url = urljoin(self.url, "/pypi/")
        
        if self.search_url is None:
            # PyPI 搜索 API
            self.search_url = "https://pypi.org/pypi"


class RepositoryError(Exception):
    """仓库操作错误"""
    pass


class NetworkError(RepositoryError):
    """网络错误"""
    pass


class PackageNotFoundError(RepositoryError):
    """包未找到错误"""
    pass


class BaseRepositoryClient(ABC):
    """仓库客户端抽象基类"""
    
    def __init__(self, config: RepositoryConfig, timeout: int = 30):
        """
        初始化仓库客户端
        
        Args:
            config: 仓库配置
            timeout: 请求超时时间（秒）
        """
        self.config = config
        self.timeout = timeout
        self._cache: Dict[str, Any] = {}
    
    def _make_request(self, url: str, method: str = "GET") -> Any:
        """
        发送 HTTP 请求
        
        Args:
            url: 请求 URL
            method: HTTP 方法
            
        Returns:
            Any: 响应数据
            
        Raises:
            NetworkError: 网络请求失败
        """
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "SimplePackageManager/1.0",
                    "Accept": "application/json"
                },
                method=method
            )
            
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                content_type = response.headers.get("Content-Type", "")
                
                if "application/json" in content_type:
                    return json.loads(response.read().decode("utf-8"))
                else:
                    return response.read().decode("utf-8")
        
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise PackageNotFoundError(f"Package not found (HTTP 404)")
            raise NetworkError(f"HTTP Error {e.code}: {e.reason}")
        
        except urllib.error.URLError as e:
            raise NetworkError(f"Network error: {e.reason}")
        
        except json.JSONDecodeError as e:
            raise RepositoryError(f"Invalid JSON response: {e}")
    
    @abstractmethod
    def get_package_info(self, package_name: str, version: Optional[str] = None) -> Optional[PackageInfo]:
        """
        获取包信息
        
        Args:
            package_name: 包名
            version: 版本号（可选）
            
        Returns:
            Optional[PackageInfo]: 包信息
        """
        pass
    
    @abstractmethod
    def get_available_versions(self, package_name: str) -> List[str]:
        """
        获取包的所有可用版本
        
        Args:
            package_name: 包名
            
        Returns:
            List[str]: 版本列表
        """
        pass
    
    @abstractmethod
    def search(self, query: str) -> List[Dict[str, Any]]:
        """
        搜索包
        
        Args:
            query: 搜索关键词
            
        Returns:
            List[Dict]: 搜索结果列表
        """
        pass


class PyPIClient(BaseRepositoryClient):
    """PyPI 仓库客户端"""
    
    def _normalize_package_name(self, name: str) -> str:
        """
        规范化包名（PyPI 规范）
        
        Args:
            name: 原始包名
            
        Returns:
            str: 规范化的包名
        """
        return re.sub(r"[-_.]+", "-", name).lower()
    
    def _parse_release_data(self, package_name: str, version: str, release_data: Dict) -> PackageInfo:
        """
        解析 PyPI 发布数据为 PackageInfo
        
        Args:
            package_name: 包名
            version: 版本号
            release_data: PyPI API 返回的发布数据
            
        Returns:
            PackageInfo: 包信息对象
        """
        # 解析依赖
        dependencies = []
        requires_dist = release_data.get("requires_dist", [])
        
        if requires_dist:
            for dep_str in requires_dist:
                try:
                    # 解析依赖字符串，处理 extras 和环境标记
                    # 例如: "requests>=2.25.0; extra == 'security'"
                    # 简化处理：只提取基本依赖
                    
                    # 移除环境标记
                    if ";" in dep_str:
                        dep_str = dep_str.split(";")[0].strip()
                    
                    # 解析依赖
                    dep = DependencyParser.parse(dep_str)
                    dependencies.append(dep)
                    
                except ValueError:
                    # 解析失败，跳过
                    continue
        
        # 提取元数据
        info = release_data.get("info", {})
        
        return PackageInfo(
            name=package_name,
            version=version,
            description=info.get("summary", ""),
            author=info.get("author", ""),
            license=info.get("license", ""),
            dependencies=dependencies,
            extras={}  # 简化处理，暂不解析 extras
        )
    
    def get_package_info(self, package_name: str, version: Optional[str] = None) -> Optional[PackageInfo]:
        """
        从 PyPI 获取包信息
        
        Args:
            package_name: 包名
            version: 版本号（可选，None 表示最新版本）
            
        Returns:
            Optional[PackageInfo]: 包信息
            
        Raises:
            PackageNotFoundError: 包不存在
            NetworkError: 网络错误
        """
        normalized_name = self._normalize_package_name(package_name)
        
        # 构建 API URL
        if version:
            api_url = f"{self.config.api_url.rstrip('/')}/{normalized_name}/{version}/json"
        else:
            api_url = f"{self.config.api_url.rstrip('/')}/{normalized_name}/json"
        
        # 检查缓存
        cache_key = f"info:{normalized_name}:{version or 'latest'}"
        if cache_key in self._cache:
            return self._cache[cache_key]
        
        try:
            data = self._make_request(api_url)
            
            # 获取版本
            if version is None:
                version = data.get("info", {}).get("version", "")
            
            package_info = self._parse_release_data(package_name, version, data)
            self._cache[cache_key] = package_info
            
            return package_info
            
        except PackageNotFoundError:
            return None
    
    def get_available_versions(self, package_name: str) -> List[str]:
        """
        获取包的所有可用版本
        
        Args:
            package_name: 包名
            
        Returns:
            List[str]: 版本列表，按版本号降序排列
            
        Raises:
            NetworkError: 网络错误
        """
        normalized_name = self._normalize_package_name(package_name)
        
        # 检查缓存
        cache_key = f"versions:{normalized_name}"
        if cache_key in self._cache:
            return self._cache[cache_key]
        
        try:
            # 使用 Simple API 获取版本列表
            # PyPI Simple API: /simple/<package>/
            simple_url = f"{self.config.url.rstrip('/')}/{normalized_name}/"
            
            # 尝试使用 JSON API 先获取
            api_url = f"{self.config.api_url.rstrip('/')}/{normalized_name}/json"
            
            try:
                data = self._make_request(api_url)
                releases = data.get("releases", {})
                
                # 过滤出有效的版本
                versions = []
                for version, release_info in releases.items():
                    # 确保版本有实际的发布文件
                    if release_info:
                        versions.append(version)
                
                # 按版本号降序排列
                try:
                    versions.sort(key=lambda v: VersionParser.parse(v), reverse=True)
                except ValueError:
                    # 解析失败，使用字符串排序
                    versions.sort(reverse=True)
                
                self._cache[cache_key] = versions
                return versions
                
            except PackageNotFoundError:
                return []
        
        except NetworkError:
            return []
    
    def search(self, query: str) -> List[Dict[str, Any]]:
        """
        搜索包（PyPI 搜索）
        
        Args:
            query: 搜索关键词
            
        Returns:
            List[Dict]: 搜索结果列表
        """
        # PyPI 官方搜索 API 已废弃，这里使用模拟搜索
        # 实际项目中可以使用 PyPI XML-RPC API 或第三方服务
        
        results = []
        
        try:
            # 尝试直接查询包名是否存在
            package_info = self.get_package_info(query)
            if package_info:
                results.append({
                    "name": package_info.name,
                    "latest_version": package_info.version,
                    "description": package_info.description,
                    "author": package_info.author
                })
        except Exception:
            pass
        
        return results


class MockRepositoryClient(BaseRepositoryClient):
    """模拟仓库客户端（用于演示和测试）"""
    
    def __init__(self, config: RepositoryConfig):
        """
        初始化模拟客户端
        
        Args:
            config: 仓库配置
        """
        super().__init__(config)
        
        # 导入模拟数据
        from dependency_resolver import SimpleMockRepository
        self._mock_repo = SimpleMockRepository()
    
    def get_package_info(self, package_name: str, version: Optional[str] = None) -> Optional[PackageInfo]:
        """
        获取模拟包信息
        
        Args:
            package_name: 包名
            version: 版本号
            
        Returns:
            Optional[PackageInfo]: 包信息
        """
        if version is None:
            # 获取最新版本
            versions = self.get_available_versions(package_name)
            if versions:
                version = versions[0]
            else:
                return None
        
        return self._mock_repo.get_package_info(package_name, version)
    
    def get_available_versions(self, package_name: str) -> List[str]:
        """
        获取模拟版本列表
        
        Args:
            package_name: 包名
            
        Returns:
            List[str]: 版本列表
        """
        return self._mock_repo.get_available_versions(package_name)
    
    def search(self, query: str) -> List[Dict[str, Any]]:
        """
        模拟搜索
        
        Args:
            query: 搜索关键词
            
        Returns:
            List[Dict]: 搜索结果
        """
        results = []
        
        if hasattr(self._mock_repo, 'packages'):
            for name, versions in self._mock_repo.packages.items():
                if query.lower() in name.lower():
                    # 获取最新版本
                    sorted_versions = sorted(
                        versions.keys(),
                        key=lambda v: VersionParser.parse(v),
                        reverse=True
                    )
                    latest_version = sorted_versions[0] if sorted_versions else None
                    latest_info = versions.get(latest_version) if latest_version else None
                    
                    results.append({
                        "name": name,
                        "latest_version": latest_version,
                        "description": latest_info.description if latest_info else "",
                        "available_versions": list(versions.keys())
                    })
        
        return results


class RepositoryManager:
    """仓库管理器"""
    
    def __init__(self, config_manager: Optional[ConfigManager] = None):
        """
        初始化仓库管理器
        
        Args:
            config_manager: 配置管理器实例
        """
        self.config_manager = config_manager or get_config()
        self._clients: Dict[str, BaseRepositoryClient] = {}
    
    def _create_client(self, repo_name: str) -> BaseRepositoryClient:
        """
        创建仓库客户端
        
        Args:
            repo_name: 仓库名称
            
        Returns:
            BaseRepositoryClient: 仓库客户端
        """
        repos = self.config_manager.list_repositories()
        
        if repo_name not in repos:
            raise ValueError(f"Repository '{repo_name}' not configured")
        
        url = repos[repo_name]
        
        # 创建配置
        config = RepositoryConfig(
            name=repo_name,
            url=url,
            type="pypi"
        )
        
        # 根据 URL 判断使用真实客户端还是模拟客户端
        # 对于演示目的，使用模拟客户端
        # 实际使用时可以根据 URL 切换
        
        # 检查是否是本地或测试 URL
        is_mock = (
            "localhost" in url.lower() or
            "127.0.0.1" in url or
            "example.com" in url.lower() or
            "test" in url.lower()
        )
        
        # 默认为演示使用模拟客户端
        # 实际项目中应该使用 PyPIClient
        return MockRepositoryClient(config)
        
        # 真实 PyPI 客户端代码（取消注释使用）:
        # return PyPIClient(config)
    
    def get_client(self, repo_name: Optional[str] = None) -> BaseRepositoryClient:
        """
        获取仓库客户端
        
        Args:
            repo_name: 仓库名称，None 表示使用当前默认仓库
            
        Returns:
            BaseRepositoryClient: 仓库客户端
        """
        if repo_name is None:
            repo_name = self.config_manager.current_repo
        
        if repo_name not in self._clients:
            self._clients[repo_name] = self._create_client(repo_name)
        
        return self._clients[repo_name]
    
    def search_packages(self, query: str, repo_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        搜索包
        
        Args:
            query: 搜索关键词
            repo_name: 仓库名称（可选）
            
        Returns:
            List[Dict]: 搜索结果列表
        """
        client = self.get_client(repo_name)
        return client.search(query)
    
    def get_package_info(
        self,
        package_name: str,
        version: Optional[str] = None,
        repo_name: Optional[str] = None
    ) -> Optional[PackageInfo]:
        """
        获取包信息
        
        Args:
            package_name: 包名
            version: 版本号（可选）
            repo_name: 仓库名称（可选）
            
        Returns:
            Optional[PackageInfo]: 包信息
        """
        client = self.get_client(repo_name)
        return client.get_package_info(package_name, version)
    
    def get_available_versions(
        self,
        package_name: str,
        repo_name: Optional[str] = None
    ) -> List[str]:
        """
        获取包的所有可用版本
        
        Args:
            package_name: 包名
            repo_name: 仓库名称（可选）
            
        Returns:
            List[str]: 版本列表
        """
        client = self.get_client(repo_name)
        return client.get_available_versions(package_name)
    
    def list_repositories(self) -> Dict[str, str]:
        """
        列出所有配置的仓库
        
        Returns:
            Dict[str, str]: 仓库名称到 URL 的映射
        """
        return self.config_manager.list_repositories()
    
    def get_current_repository(self) -> Tuple[str, str]:
        """
        获取当前使用的仓库
        
        Returns:
            Tuple[str, str]: (仓库名称, 仓库 URL)
        """
        name = self.config_manager.current_repo
        url = self.config_manager.current_repo_url
        return (name, url)
    
    def switch_repository(self, name: str) -> bool:
        """
        切换仓库
        
        Args:
            name: 仓库名称
            
        Returns:
            bool: 是否切换成功
        """
        return self.config_manager.switch_repository(name)
    
    def add_repository(self, name: str, url: str) -> bool:
        """
        添加新仓库
        
        Args:
            name: 仓库名称
            url: 仓库 URL
            
        Returns:
            bool: 是否添加成功
        """
        return self.config_manager.add_repository(name, url)
    
    def remove_repository(self, name: str) -> bool:
        """
        移除仓库（旧 API，保留向后兼容）
        
        新代码应使用 remove_repository_safe()
        
        Args:
            name: 仓库名称
            
        Returns:
            bool: 是否移除成功
        """
        success = self.config_manager.remove_repository(name)
        if success and name in self._clients:
            del self._clients[name]
        return success
    
    def get_config_summary(self) -> ConfigSummary:
        """
        获取配置摘要（解耦配置模块内部实现）
        
        委托给 config_manager.get_config_summary()
        
        Returns:
            ConfigSummary: 配置摘要对象
        """
        return self.config_manager.get_config_summary()
    
    def add_repository_safe(self, name: str, url: str) -> Result[RepositoryInfo]:
        """
        添加新仓库（新 API，返回标准 Result 对象）
        
        Args:
            name: 仓库名称
            url: 仓库 URL
            
        Returns:
            Result[RepositoryInfo]: 包含添加的仓库信息或错误信息
        """
        result = self.config_manager.add_repository_safe(name, url)
        return result
    
    def remove_repository_safe(self, name: str) -> Result[RepositoryInfo]:
        """
        移除仓库（新 API，返回标准 Result 对象）
        
        Args:
            name: 仓库名称
            
        Returns:
            Result[RepositoryInfo]: 包含移除的仓库信息或错误信息
        """
        result = self.config_manager.remove_repository_safe(name)
        
        if result.is_success and name in self._clients:
            del self._clients[name]
        
        return result
    
    def switch_repository_safe(self, name: str) -> Result[RepositoryInfo]:
        """
        切换仓库（新 API，返回标准 Result 对象）
        
        Args:
            name: 仓库名称
            
        Returns:
            Result[RepositoryInfo]: 包含切换后的仓库信息或错误信息
        """
        return self.config_manager.switch_repository_safe(name)


# 全局仓库管理器实例
_repo_manager_instance: Optional[RepositoryManager] = None


def get_repository_manager() -> RepositoryManager:
    """
    获取全局仓库管理器实例（单例模式）
    
    Returns:
        RepositoryManager: 仓库管理器实例
    """
    global _repo_manager_instance
    if _repo_manager_instance is None:
        _repo_manager_instance = RepositoryManager()
    return _repo_manager_instance
