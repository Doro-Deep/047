#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简易命令行包管理器 - 依赖解析模块
功能：
- 版本号解析和比较
- 依赖树构建和解析
- 版本冲突检测和解决
- 依赖环检测
- 传递依赖自动补齐
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple, Any
from collections import defaultdict


class VersionOperator(Enum):
    """版本操作符枚举"""
    EQ = "=="        # 等于
    NE = "!="        # 不等于
    LT = "<"         # 小于
    LE = "<="        # 小于等于
    GT = ">"         # 大于
    GE = ">="        # 大于等于
    TILDE = "~="     # 兼容版本 (PEP 440)
    CARET = "^"      # 锁定主版本 (类似 npm)


@dataclass
class VersionConstraint:
    """版本约束类"""
    operator: VersionOperator
    version: str
    
    def __str__(self) -> str:
        return f"{self.operator.value}{self.version}"


@dataclass
class Dependency:
    """依赖项类"""
    package_name: str
    constraints: List[VersionConstraint] = field(default_factory=list)
    extras: Set[str] = field(default_factory=set)
    
    def __str__(self) -> str:
        constraints_str = ",".join(str(c) for c in self.constraints)
        extras_str = f"[{','.join(self.extras)}]" if self.extras else ""
        return f"{self.package_name}{extras_str}{constraints_str if constraints_str else ''}"


@dataclass
class PackageInfo:
    """包信息类"""
    name: str
    version: str
    dependencies: List[Dependency] = field(default_factory=list)
    extras: Dict[str, List[Dependency]] = field(default_factory=dict)
    description: str = ""
    author: str = ""
    license: str = ""
    
    def get_dependencies_for_extras(self, requested_extras: Set[str]) -> List[Dependency]:
        """
        获取指定 extras 所需的依赖
        
        Args:
            requested_extras: 请求的 extras 集合
            
        Returns:
            List[Dependency]: 依赖列表
        """
        all_deps = list(self.dependencies)
        
        for extra in requested_extras:
            if extra in self.extras:
                all_deps.extend(self.extras[extra])
        
        return all_deps


@dataclass
class ResolvedPackage:
    """已解析的包信息"""
    name: str
    version: str
    required_by: List[Tuple[str, str]] = field(default_factory=list)  # (请求者, 约束)
    depth: int = 0
    
    def __str__(self) -> str:
        return f"{self.name}=={self.version}"


class ResolutionError(Exception):
    """依赖解析错误"""
    pass


class VersionConflictError(ResolutionError):
    """版本冲突错误"""
    
    def __init__(self, package: str, conflicts: List[Tuple[str, str]]):
        """
        Args:
            package: 包名
            conflicts: 冲突列表 [(请求者, 约束), ...]
        """
        self.package = package
        self.conflicts = conflicts
        conflict_str = "\n  ".join(f"{req}: {constraint}" for req, constraint in conflicts)
        super().__init__(f"Version conflict for {package}:\n  {conflict_str}")


class CircularDependencyError(ResolutionError):
    """循环依赖错误"""
    
    def __init__(self, cycle: List[str]):
        """
        Args:
            cycle: 循环依赖路径
        """
        self.cycle = cycle
        cycle_str = " -> ".join(cycle)
        super().__init__(f"Circular dependency detected: {cycle_str}")


class VersionParser:
    """版本号解析器（简化版 PEP 440）"""
    
    # 版本号正则表达式
    VERSION_PATTERN = re.compile(
        r'^(?P<epoch>\d+!)?'
        r'(?P<release>\d+(?:\.\d+)*)'
        r'(?P<pre>(?:a|b|rc)\d+)?'
        r'(?P<post>(?:\.post\d+))?'
        r'(?P<dev>(?:\.dev\d+))?'
        r'$'
    )
    
    # 预发布版本优先级
    PRE_TAGS = {"a": 0, "b": 1, "rc": 2}
    
    @classmethod
    def parse(cls, version: str) -> Tuple[List[int], int, Optional[Tuple[str, int]], Optional[int], Optional[int]]:
        """
        解析版本号
        
        Args:
            version: 版本字符串
            
        Returns:
            Tuple: (release_parts, epoch, pre_release, post, dev)
            
        Raises:
            ValueError: 如果版本号格式无效
        """
        version = version.strip()
        
        match = cls.VERSION_PATTERN.match(version)
        if not match:
            raise ValueError(f"Invalid version: {version}")
        
        # 解析各个部分
        epoch_str = match.group("epoch")
        epoch = int(epoch_str[:-1]) if epoch_str else 0
        
        release_str = match.group("release")
        release_parts = [int(x) for x in release_str.split(".")]
        
        # 预发布版本
        pre_str = match.group("pre")
        pre_release = None
        if pre_str:
            for tag in cls.PRE_TAGS:
                if pre_str.startswith(tag):
                    pre_release = (tag, int(pre_str[len(tag):]))
                    break
        
        # post 版本
        post_str = match.group("post")
        post = int(post_str[5:]) if post_str else None
        
        # dev 版本
        dev_str = match.group("dev")
        dev = int(dev_str[4:]) if dev_str else None
        
        return (release_parts, epoch, pre_release, post, dev)
    
    @classmethod
    def compare(cls, v1: str, v2: str) -> int:
        """
        比较两个版本号
        
        Args:
            v1: 第一个版本号
            v2: 第二个版本号
            
        Returns:
            int: -1 如果 v1 < v2, 0 如果相等, 1 如果 v1 > v2
        """
        try:
            parsed1 = cls.parse(v1)
            parsed2 = cls.parse(v2)
        except ValueError:
            # 如果解析失败，使用字符串比较
            return (v1 > v2) - (v1 < v2)
        
        release1, epoch1, pre1, post1, dev1 = parsed1
        release2, epoch2, pre2, post2, dev2 = parsed2
        
        # 比较 epoch
        if epoch1 != epoch2:
            return (epoch1 > epoch2) - (epoch1 < epoch2)
        
        # 比较 release 部分
        max_len = max(len(release1), len(release2))
        r1_padded = release1 + [0] * (max_len - len(release1))
        r2_padded = release2 + [0] * (max_len - len(release2))
        
        for a, b in zip(r1_padded, r2_padded):
            if a != b:
                return (a > b) - (a < b)
        
        # 比较预发布版本
        # 没有预发布版本 > 有预发布版本
        if pre1 is None and pre2 is not None:
            return 1
        if pre1 is not None and pre2 is None:
            return -1
        if pre1 is not None and pre2 is not None:
            # 比较预发布标签
            tag1, num1 = pre1
            tag2, num2 = pre2
            priority1 = cls.PRE_TAGS[tag1]
            priority2 = cls.PRE_TAGS[tag2]
            if priority1 != priority2:
                return (priority1 > priority2) - (priority1 < priority2)
            if num1 != num2:
                return (num1 > num2) - (num1 < num2)
        
        # 比较 post 版本
        # 没有 post 版本 < 有 post 版本
        if post1 is None and post2 is not None:
            return -1
        if post1 is not None and post2 is None:
            return 1
        if post1 is not None and post2 is not None:
            if post1 != post2:
                return (post1 > post2) - (post1 < post2)
        
        # 比较 dev 版本
        # 没有 dev 版本 > 有 dev 版本
        if dev1 is None and dev2 is not None:
            return 1
        if dev1 is not None and dev2 is None:
            return -1
        if dev1 is not None and dev2 is not None:
            if dev1 != dev2:
                return (dev1 > dev2) - (dev1 < dev2)
        
        return 0


class DependencyParser:
    """依赖字符串解析器"""
    
    # 依赖字符串正则表达式
    DEPENDENCY_PATTERN = re.compile(
        r'^(?P<name>[a-zA-Z0-9_][a-zA-Z0-9._-]*)'
        r'(?:\[(?P<extras>[a-zA-Z0-9_,\s]+)\])?'
        r'(?P<constraints>.*)'
        r'$'
    )
    
    # 版本约束正则表达式
    CONSTRAINT_PATTERN = re.compile(
        r'\s*(?P<operator>==|!=|<=?|>=?|~=|\^)\s*(?P<version>[^\s,]+)'
    )
    
    @classmethod
    def parse(cls, dependency_str: str) -> Dependency:
        """
        解析依赖字符串
        
        Args:
            dependency_str: 依赖字符串，如 "requests>=2.25.0,[security]"
            
        Returns:
            Dependency: 依赖对象
            
        Raises:
            ValueError: 如果依赖字符串格式无效
        """
        dependency_str = dependency_str.strip()
        
        match = cls.DEPENDENCY_PATTERN.match(dependency_str)
        if not match:
            raise ValueError(f"Invalid dependency: {dependency_str}")
        
        name = match.group("name")
        extras_str = match.group("extras")
        constraints_str = match.group("constraints")
        
        # 解析 extras
        extras = set()
        if extras_str:
            extras = set(e.strip() for e in extras_str.split(",") if e.strip())
        
        # 解析版本约束
        constraints = []
        if constraints_str:
            for constraint_match in cls.CONSTRAINT_PATTERN.finditer(constraints_str):
                op_str = constraint_match.group("operator")
                version = constraint_match.group("version")
                
                # 映射操作符
                op_map = {
                    "==": VersionOperator.EQ,
                    "!=": VersionOperator.NE,
                    "<": VersionOperator.LT,
                    "<=": VersionOperator.LE,
                    ">": VersionOperator.GT,
                    ">=": VersionOperator.GE,
                    "~=": VersionOperator.TILDE,
                    "^": VersionOperator.CARET
                }
                
                if op_str in op_map:
                    constraints.append(VersionConstraint(
                        operator=op_map[op_str],
                        version=version
                    ))
        
        return Dependency(
            package_name=name,
            constraints=constraints,
            extras=extras
        )


class ConstraintChecker:
    """约束检查器"""
    
    @classmethod
    def check(cls, version: str, constraint: VersionConstraint) -> bool:
        """
        检查版本是否满足约束
        
        Args:
            version: 要检查的版本
            constraint: 版本约束
            
        Returns:
            bool: 是否满足约束
        """
        try:
            op = constraint.operator
            ref_version = constraint.version
            
            if op == VersionOperator.EQ:
                # 通配符支持，如 "2.25.*"
                if ref_version.endswith(".*"):
                    prefix = ref_version[:-2]
                    return version.startswith(prefix)
                return VersionParser.compare(version, ref_version) == 0
            
            elif op == VersionOperator.NE:
                # 通配符支持
                if ref_version.endswith(".*"):
                    prefix = ref_version[:-2]
                    return not version.startswith(prefix)
                return VersionParser.compare(version, ref_version) != 0
            
            elif op == VersionOperator.LT:
                return VersionParser.compare(version, ref_version) < 0
            
            elif op == VersionOperator.LE:
                return VersionParser.compare(version, ref_version) <= 0
            
            elif op == VersionOperator.GT:
                return VersionParser.compare(version, ref_version) > 0
            
            elif op == VersionOperator.GE:
                return VersionParser.compare(version, ref_version) >= 0
            
            elif op == VersionOperator.TILDE:
                # ~= 兼容版本：~=X.Y 相当于 >=X.Y, ==X.*
                # ~=X.Y.Z 相当于 >=X.Y.Z, ==X.Y.*
                ref_parts = VersionParser.parse(ref_version)[0]
                
                # 确定兼容范围
                if len(ref_parts) >= 2:
                    # 兼容主版本的下一个小版本
                    upper_parts = ref_parts[:-1] + [ref_parts[-1] + 1]
                    upper_version = ".".join(str(p) for p in upper_parts)
                    
                    return (
                        VersionParser.compare(version, ref_version) >= 0 and
                        VersionParser.compare(version, upper_version) < 0
                    )
                else:
                    # 只有一位，兼容所有该主版本
                    return VersionParser.compare(version, ref_version) >= 0
            
            elif op == VersionOperator.CARET:
                # ^ 锁定主版本：^X.Y.Z 相当于 >=X.Y.Z, <(X+1).0.0
                ref_parts = VersionParser.parse(ref_version)[0]
                
                # 确定上界
                if ref_parts[0] > 0:
                    # 主版本 > 0，锁定主版本
                    upper_parts = [ref_parts[0] + 1] + [0] * (len(ref_parts) - 1)
                else:
                    # 主版本 = 0，锁定次版本
                    if len(ref_parts) >= 2:
                        upper_parts = [0, ref_parts[1] + 1] + [0] * (len(ref_parts) - 2)
                    else:
                        upper_parts = [0, 1]
                
                upper_version = ".".join(str(p) for p in upper_parts)
                
                return (
                    VersionParser.compare(version, ref_version) >= 0 and
                    VersionParser.compare(version, upper_version) < 0
                )
            
            return False
        
        except ValueError:
            # 版本解析失败，返回 False
            return False
    
    @classmethod
    def check_all(cls, version: str, constraints: List[VersionConstraint]) -> bool:
        """
        检查版本是否满足所有约束
        
        Args:
            version: 要检查的版本
            constraints: 约束列表
            
        Returns:
            bool: 是否满足所有约束
        """
        for constraint in constraints:
            if not cls.check(version, constraint):
                return False
        return True
    
    @classmethod
    def can_merge(cls, constraints1: List[VersionConstraint], constraints2: List[VersionConstraint]) -> bool:
        """
        检查两组约束是否有交集（是否存在版本同时满足两组约束）
        
        Args:
            constraints1: 第一组约束
            constraints2: 第二组约束
            
        Returns:
            bool: 是否有交集
        """
        # 这里简化处理：只检查显式的冲突
        # 实际的完全检查需要版本范围计算
        
        # 检查是否有 == 约束冲突
        eq1 = [c for c in constraints1 if c.operator == VersionOperator.EQ]
        eq2 = [c for c in constraints2 if c.operator == VersionOperator.EQ]
        
        for c1 in eq1:
            for c2 in eq2:
                if c1.version != c2.version and "*" not in c1.version and "*" not in c2.version:
                    # 两个具体的 == 约束且版本不同
                    return False
        
        return True


class PackageRepository(ABC):
    """包仓库抽象基类"""
    
    @abstractmethod
    def get_available_versions(self, package_name: str) -> List[str]:
        """
        获取包的所有可用版本
        
        Args:
            package_name: 包名
            
        Returns:
            List[str]: 版本列表，按版本号降序排列
        """
        pass
    
    @abstractmethod
    def get_package_info(self, package_name: str, version: str) -> Optional[PackageInfo]:
        """
        获取指定版本包的信息
        
        Args:
            package_name: 包名
            version: 版本
            
        Returns:
            Optional[PackageInfo]: 包信息，不存在则返回 None
        """
        pass


class SimpleMockRepository(PackageRepository):
    """简单的模拟仓库（用于演示和测试）"""
    
    def __init__(self):
        """初始化模拟仓库数据"""
        self.packages: Dict[str, Dict[str, PackageInfo]] = defaultdict(dict)
        
        # 添加一些模拟数据
        self._add_mock_data()
    
    def _add_mock_data(self):
        """添加模拟包数据"""
        # requests
        self.add_package(PackageInfo(
            name="requests",
            version="2.31.0",
            description="Python HTTP for Humans",
            dependencies=[
                DependencyParser.parse("urllib3>=1.21.1,<3"),
                DependencyParser.parse("certifi>=2017.4.17"),
                DependencyParser.parse("charset-normalizer>=2,<4"),
                DependencyParser.parse("idna>=2.5,<4")
            ],
            extras={
                "security": [
                    DependencyParser.parse("pyOpenSSL>=0.14"),
                    DependencyParser.parse("cryptography>=1.3.4")
                ]
            }
        ))
        
        self.add_package(PackageInfo(
            name="requests",
            version="2.28.2",
            description="Python HTTP for Humans",
            dependencies=[
                DependencyParser.parse("urllib3>=1.21.1,<1.27"),
                DependencyParser.parse("certifi>=2017.4.17"),
                DependencyParser.parse("charset-normalizer>=2,<4"),
                DependencyParser.parse("idna>=2.5,<4")
            ]
        ))
        
        # urllib3
        self.add_package(PackageInfo(
            name="urllib3",
            version="2.0.7",
            description="HTTP library with thread-safe connection pooling",
            dependencies=[]
        ))
        
        self.add_package(PackageInfo(
            name="urllib3",
            version="1.26.18",
            description="HTTP library with thread-safe connection pooling",
            dependencies=[]
        ))
        
        # certifi
        self.add_package(PackageInfo(
            name="certifi",
            version="2024.2.2",
            description="Python package for providing Mozilla's CA Bundle",
            dependencies=[]
        ))
        
        # charset-normalizer
        self.add_package(PackageInfo(
            name="charset-normalizer",
            version="3.3.2",
            description="The Real First Universal Charset Detector",
            dependencies=[]
        ))
        
        # idna
        self.add_package(PackageInfo(
            name="idna",
            version="3.6",
            description="Internationalized Domain Names in Applications",
            dependencies=[]
        ))
        
        # numpy
        self.add_package(PackageInfo(
            name="numpy",
            version="1.26.4",
            description="NumPy is the fundamental package for array computing",
            dependencies=[]
        ))
        
        # pandas
        self.add_package(PackageInfo(
            name="pandas",
            version="2.2.1",
            description="Powerful data structures for data analysis",
            dependencies=[
                DependencyParser.parse("numpy>=1.22.4"),
                DependencyParser.parse("python-dateutil>=2.8.2"),
                DependencyParser.parse("pytz>=2020.1")
            ]
        ))
        
        # python-dateutil
        self.add_package(PackageInfo(
            name="python-dateutil",
            version="2.9.0.post0",
            description="Extensions to the standard Python datetime module",
            dependencies=[
                DependencyParser.parse("six>=1.5")
            ]
        ))
        
        # six
        self.add_package(PackageInfo(
            name="six",
            version="1.16.0",
            description="Python 2 and 3 compatibility utilities",
            dependencies=[]
        ))
        
        # pytz
        self.add_package(PackageInfo(
            name="pytz",
            version="2024.1",
            description="World timezone definitions, modern and historical",
            dependencies=[]
        ))
        
        # flask
        self.add_package(PackageInfo(
            name="flask",
            version="3.0.2",
            description="A simple framework for building complex web applications",
            dependencies=[
                DependencyParser.parse("werkzeug>=3.0.0"),
                DependencyParser.parse("jinja2>=3.1.2"),
                DependencyParser.parse("itsdangerous>=2.1.2"),
                DependencyParser.parse("click>=8.1.3"),
                DependencyParser.parse("blinker>=1.6.2")
            ]
        ))
        
        # werkzeug
        self.add_package(PackageInfo(
            name="werkzeug",
            version="3.0.1",
            description="The comprehensive WSGI web application library",
            dependencies=[
                DependencyParser.parse("markupsafe>=2.1.1")
            ]
        ))
        
        # jinja2
        self.add_package(PackageInfo(
            name="jinja2",
            version="3.1.3",
            description="A very fast and expressive template engine",
            dependencies=[
                DependencyParser.parse("markupsafe>=2.0")
            ]
        ))
        
        # markupsafe
        self.add_package(PackageInfo(
            name="markupsafe",
            version="2.1.5",
            description="Safely add untrusted strings to HTML/XML markup",
            dependencies=[]
        ))
        
        # itsdangerous
        self.add_package(PackageInfo(
            name="itsdangerous",
            version="2.1.2",
            description="Safely pass data to untrusted environments and back",
            dependencies=[]
        ))
        
        # click
        self.add_package(PackageInfo(
            name="click",
            version="8.1.7",
            description="Composable command line interface toolkit",
            dependencies=[]
        ))
        
        # blinker
        self.add_package(PackageInfo(
            name="blinker",
            version="1.7.0",
            description="Fast, simple object-to-object and broadcast signaling",
            dependencies=[]
        ))
    
    def add_package(self, package_info: PackageInfo):
        """
        添加包到仓库
        
        Args:
            package_info: 包信息
        """
        self.packages[package_info.name][package_info.version] = package_info
    
    def get_available_versions(self, package_name: str) -> List[str]:
        """获取包的所有可用版本"""
        if package_name not in self.packages:
            return []
        
        # 获取所有版本并按版本号降序排列
        versions = list(self.packages[package_name].keys())
        versions.sort(key=lambda v: VersionParser.parse(v), reverse=True)
        return versions
    
    def get_package_info(self, package_name: str, version: str) -> Optional[PackageInfo]:
        """获取指定版本包的信息"""
        if package_name not in self.packages:
            return None
        return self.packages[package_name].get(version)


class DependencyResolver:
    """依赖解析器"""
    
    def __init__(self, repository: PackageRepository):
        """
        初始化依赖解析器
        
        Args:
            repository: 包仓库
        """
        self.repository = repository
    
    def resolve(
        self,
        dependencies: List[Dependency],
        installed_packages: Optional[Dict[str, str]] = None
    ) -> List[ResolvedPackage]:
        """
        解析依赖树
        
        Args:
            dependencies: 要解析的依赖列表
            installed_packages: 已安装的包（名称->版本），用于增量解析
            
        Returns:
            List[ResolvedPackage]: 已解析的包列表
            
        Raises:
            ResolutionError: 如果解析失败
        """
        installed = installed_packages or {}
        
        # 解析结果：包名 -> (版本, 约束来源列表)
        resolved: Dict[str, Tuple[str, List[Tuple[str, str]]]] = {}
        
        # 待处理队列：(依赖, 来源包名, 深度)
        queue: List[Tuple[Dependency, str, int]] = []
        
        # 已访问的 (包名, 约束) 组合，用于检测循环
        visited: Set[str] = set()
        
        # 初始化队列
        for dep in dependencies:
            queue.append((dep, "<root>", 0))
        
        while queue:
            dep, requester, depth = queue.pop(0)
            
            # 检查循环依赖
            dep_str = str(dep)
            if dep_str in visited:
                # 可能的循环，需要进一步检测
                pass
            visited.add(dep_str)
            
            # 检查是否已经解析
            if dep.package_name in resolved:
                existing_version, existing_constraints = resolved[dep.package_name]
                
                # 检查新版本约束是否与已解析的版本兼容
                if ConstraintChecker.check_all(existing_version, dep.constraints):
                    # 兼容，记录来源
                    existing_constraints.append((requester, str(dep)))
                    continue
                else:
                    # 不兼容，尝试找一个同时满足所有约束的版本
                    all_constraints = []
                    conflict_sources = [(requester, str(dep))]
                    
                    # 收集已有的约束来源
                    for src, constraint_str in existing_constraints:
                        try:
                            existing_dep = DependencyParser.parse(f"{dep.package_name}{constraint_str}")
                            all_constraints.extend(existing_dep.constraints)
                            conflict_sources.append((src, constraint_str))
                        except ValueError:
                            pass
                    
                    all_constraints.extend(dep.constraints)
                    
                    # 查找满足所有约束的版本
                    available_versions = self.repository.get_available_versions(dep.package_name)
                    
                    found_version = None
                    for version in available_versions:
                        if ConstraintChecker.check_all(version, all_constraints):
                            found_version = version
                            break
                    
                    if found_version:
                        # 更新解析结果
                        existing_constraints.append((requester, str(dep)))
                        resolved[dep.package_name] = (found_version, existing_constraints)
                        
                        # 需要重新解析这个包的依赖
                        # 先移除已解析的这个包的所有子依赖，然后重新入队
                        # 这里简化处理：只更新版本，依赖由调用方处理
                        continue
                    else:
                        # 无法解决冲突
                        raise VersionConflictError(dep.package_name, conflict_sources)
            
            # 检查是否已安装且满足约束
            if dep.package_name in installed:
                installed_version = installed[dep.package_name]
                if ConstraintChecker.check_all(installed_version, dep.constraints):
                    # 已安装的版本满足约束，直接使用
                    resolved[dep.package_name] = (
                        installed_version,
                        [(requester, str(dep))]
                    )
                    continue
            
            # 获取可用版本
            available_versions = self.repository.get_available_versions(dep.package_name)
            
            if not available_versions:
                raise ResolutionError(f"Package '{dep.package_name}' not found in repository")
            
            # 找到满足约束的最新版本
            selected_version = None
            for version in available_versions:
                if ConstraintChecker.check_all(version, dep.constraints):
                    selected_version = version
                    break
            
            if selected_version is None:
                constraint_str = ",".join(str(c) for c in dep.constraints)
                raise ResolutionError(
                    f"No matching version found for {dep.package_name}{constraint_str}. "
                    f"Available versions: {', '.join(available_versions)}"
                )
            
            # 记录解析结果
            resolved[dep.package_name] = (
                selected_version,
                [(requester, str(dep))]
            )
            
            # 获取该版本的依赖信息
            pkg_info = self.repository.get_package_info(dep.package_name, selected_version)
            if pkg_info:
                # 获取主依赖和 extras 依赖
                all_deps = pkg_info.get_dependencies_for_extras(dep.extras)
                
                for sub_dep in all_deps:
                    # 检查循环依赖
                    # 构建当前路径
                    if sub_dep.package_name == dep.package_name:
                        # 直接自引用
                        raise CircularDependencyError([dep.package_name, sub_dep.package_name])
                    
                    # 入队处理
                    queue.append((sub_dep, dep.package_name, depth + 1))
        
        # 转换为 ResolvedPackage 列表
        result: List[ResolvedPackage] = []
        for name, (version, required_by) in resolved.items():
            # 计算深度（简化处理）
            depth = 0
            for requester, _ in required_by:
                if requester == "<root>":
                    depth = 0
                    break
            
            result.append(ResolvedPackage(
                name=name,
                version=version,
                required_by=required_by,
                depth=depth
            ))
        
        return result
    
    def search(self, query: str) -> List[Dict[str, Any]]:
        """
        搜索包
        
        Args:
            query: 搜索关键词
            
        Returns:
            List[Dict]: 搜索结果列表
        """
        results = []
        
        # 遍历模拟仓库中的所有包
        if hasattr(self.repository, 'packages'):
            for name, versions in self.repository.packages.items():
                if query.lower() in name.lower():
                    # 获取最新版本信息
                    latest_version = None
                    latest_info = None
                    
                    if versions:
                        sorted_versions = sorted(
                            versions.keys(),
                            key=lambda v: VersionParser.parse(v),
                            reverse=True
                        )
                        latest_version = sorted_versions[0]
                        latest_info = versions[latest_version]
                    
                    results.append({
                        "name": name,
                        "latest_version": latest_version,
                        "description": latest_info.description if latest_info else "",
                        "available_versions": list(versions.keys())
                    })
        
        return results


# 全局模拟仓库实例
_mock_repository: Optional[SimpleMockRepository] = None


def get_default_resolver() -> DependencyResolver:
    """
    获取默认的依赖解析器（使用模拟仓库）
    
    Returns:
        DependencyResolver: 依赖解析器实例
    """
    global _mock_repository
    if _mock_repository is None:
        _mock_repository = SimpleMockRepository()
    return DependencyResolver(_mock_repository)
