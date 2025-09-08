import asyncio
import subprocess
import tempfile
import os
import hashlib
import re
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
from loguru import logger
from pydantic import BaseModel

from ..llm.llm_client import ToolFunction
from ..utils.exceptions import HashcatError, HashAnalysisError, ValidationError


class HashAnalysis(BaseModel):
    """哈希分析结果"""
    hash_value: str
    hash_type: str
    hash_mode: int  # hashcat模式
    length: int
    charset_guess: str
    complexity_score: int
    estimated_keyspace: Optional[int] = None
    recommendations: List[str] = []


class CrackingResult(BaseModel):
    """破解结果"""
    success: bool
    plaintext: Optional[str] = None
    attack_mode: str
    time_taken: float
    attempts: Optional[int] = None
    error: Optional[str] = None
    hashcat_exit_code: Optional[int] = None


class HashcatTools:
    """优化的Hashcat工具类"""
    
    def __init__(self, hashcat_path: str = "hashcat"):
        self.hashcat_path = hashcat_path
        self.temp_files = []
        
        # 常用哈希模式映射
        self.hash_modes = {
            "md5": 0,
            "sha1": 100,
            "sha224": 1300,
            "sha256": 1400,
            "sha384": 10800,
            "sha512": 1700,
            "ntlm": 1000,
            "bcrypt": 3200
        }
    
    def _create_temp_file(self, content: str, suffix: str = ".txt") -> str:
        """创建临时文件"""
        with tempfile.NamedTemporaryFile(mode='w', suffix=suffix, delete=False) as f:
            f.write(content)
            self.temp_files.append(f.name)
            return f.name
    
    def cleanup_temp_files(self):
        """清理临时文件"""
        for temp_file in self.temp_files:
            try:
                if os.path.exists(temp_file):
                    os.unlink(temp_file)
            except Exception as e:
                logger.warning(f"Failed to delete temp file {temp_file}: {e}")
        self.temp_files.clear()
    
    async def analyze_hash(self, hash_value: str) -> HashAnalysis:
        """
        智能分析哈希值
        
        Args:
            hash_value: 要分析的哈希值
            
        Returns:
            HashAnalysis: 哈希分析结果
        """
        try:
            hash_value = hash_value.strip().lower()
            length = len(hash_value)
            
            # 检测哈希类型
            hash_type, hash_mode = self._detect_hash_type(hash_value, length)
            
            # 推测字符集和复杂度
            charset_guess, complexity_score = self._analyze_characteristics(hash_value, hash_type)
            
            # 估算密钥空间
            estimated_keyspace = self._estimate_keyspace(hash_type, charset_guess)
            
            # 生成建议
            recommendations = self._generate_recommendations(hash_type, complexity_score, estimated_keyspace)
            
            return HashAnalysis(
                hash_value=hash_value,
                hash_type=hash_type,
                hash_mode=hash_mode,
                length=length,
                charset_guess=charset_guess,
                complexity_score=complexity_score,
                estimated_keyspace=estimated_keyspace,
                recommendations=recommendations
            )
            
        except Exception as e:
            logger.error(f"Error analyzing hash: {e}")
            raise HashAnalysisError(f"Failed to analyze hash: {e}")
    
    def _detect_hash_type(self, hash_value: str, length: int) -> Tuple[str, int]:
        """检测哈希类型"""
        # 检查是否只包含十六进制字符
        is_hex = re.match(r'^[a-f0-9]+$', hash_value)
        
        if is_hex:
            if length == 32:
                return "md5", 0
            elif length == 40:
                return "sha1", 100
            elif length == 56:
                return "sha224", 1300
            elif length == 64:
                return "sha256", 1400
            elif length == 96:
                return "sha384", 10800
            elif length == 128:
                return "sha512", 1700
        
        # BCrypt格式检查
        if hash_value.startswith('$2'):
            return "bcrypt", 3200
        
        # NTLM通常也是32位十六进制，但可能有大写
        if length == 32 and re.match(r'^[A-Fa-f0-9]+$', hash_value):
            return "ntlm", 1000
        
        return "unknown", -1
    
    def _analyze_characteristics(self, hash_value: str, hash_type: str) -> Tuple[str, int]:
        """分析哈希特征"""
        charset_guess = "?a"  # 默认全字符集
        complexity_score = 5  # 1-10，10最复杂
        
        if hash_type in ["md5", "sha1"]:
            # 这些通常用于简单密码
            charset_guess = "?l?d"
            complexity_score = 3
        elif hash_type == "ntlm":
            # NTLM可能包含大小写
            charset_guess = "?l?u?d"
            complexity_score = 4
        elif hash_type in ["sha256", "sha512"]:
            # 这些通常用于更强的密码
            charset_guess = "?l?u?d?s"
            complexity_score = 6
        elif hash_type == "bcrypt":
            # BCrypt通常用于非常强的密码
            charset_guess = "?a"
            complexity_score = 8
        
        return charset_guess, complexity_score
    
    def _estimate_keyspace(self, hash_type: str, charset: str) -> Optional[int]:
        """估算密钥空间"""
        # 字符集大小映射
        charset_sizes = {
            "?l": 26,    # 小写字母
            "?u": 26,    # 大写字母  
            "?d": 10,    # 数字
            "?s": 33,    # 特殊字符
            "?a": 95     # 所有可打印字符
        }
        
        # 计算字符集大小
        total_chars = 0
        if "?l" in charset:
            total_chars += 26
        if "?u" in charset:
            total_chars += 26
        if "?d" in charset:
            total_chars += 10
        if "?s" in charset:
            total_chars += 33
        if charset == "?a":
            total_chars = 95
        
        if total_chars == 0:
            return None
        
        # 假设密码长度范围
        if hash_type in ["md5", "ntlm"]:
            avg_length = 7  # 假设平均7位
        elif hash_type in ["sha1"]:
            avg_length = 8
        else:
            avg_length = 9
        
        return total_chars ** avg_length
    
    def _generate_recommendations(self, hash_type: str, complexity: int, keyspace: Optional[int]) -> List[str]:
        """生成破解建议"""
        recommendations = []
        
        if hash_type == "unknown":
            recommendations.append("无法识别哈希类型，请手动指定")
            return recommendations
        
        # 基于复杂度的建议
        if complexity <= 3:
            recommendations.append("建议优先使用常见密码字典攻击")
            recommendations.append("可以尝试4-8位暴力破解")
        elif complexity <= 5:
            recommendations.append("建议先使用字典+规则攻击")
            recommendations.append("然后尝试6-10位暴力破解")
        else:
            recommendations.append("建议仅使用大型字典攻击")
            recommendations.append("暴力破解可能需要很长时间")
        
        # 基于哈希类型的建议
        if hash_type in ["md5", "sha1"]:
            recommendations.append(f"{hash_type.upper()}相对较弱，破解成功率较高")
        elif hash_type == "bcrypt":
            recommendations.append("BCrypt是强哈希算法，破解难度极高")
        
        # 基于密钥空间的建议
        if keyspace and keyspace < 1000000:  # 小于100万
            recommendations.append("密钥空间较小，暴力破解可行")
        elif keyspace and keyspace > 1000000000:  # 大于10亿
            recommendations.append("密钥空间极大，建议专注于字典攻击")
        
        return recommendations
    
    async def run_dictionary_attack(
        self,
        hash_value: str,
        wordlist_path: str,
        hash_mode: int = 0,
        rules_file: Optional[str] = None,
        timeout: int = 300
    ) -> CrackingResult:
        """执行优化的字典攻击"""
        start_time = datetime.now()
        
        try:
            # 验证输入
            if not os.path.exists(wordlist_path):
                raise ValidationError(f"Wordlist file not found: {wordlist_path}")
            
            # 创建哈希文件
            hash_file = self._create_temp_file(hash_value, ".hash")
            
            # 构建命令
            cmd = [
                self.hashcat_path,
                "-m", str(hash_mode),
                "-a", "0",  # 字典攻击
                hash_file,
                wordlist_path,
                "--quiet",
                "--potfile-disable",
                "--outfile-format", "2",
                "--status",
                "--status-timer", "10"
            ]
            
            if rules_file and os.path.exists(rules_file):
                cmd.extend(["-r", rules_file])
            
            logger.info(f"Running dictionary attack: {' '.join(cmd[:6])}... (truncated)")
            
            # 执行命令
            result = await self._execute_hashcat(cmd, timeout)
            
            return CrackingResult(
                success=result["success"],
                plaintext=result.get("plaintext"),
                attack_mode="dictionary",
                time_taken=(datetime.now() - start_time).total_seconds(),
                error=result.get("error"),
                hashcat_exit_code=result.get("exit_code")
            )
            
        except Exception as e:
            logger.error(f"Dictionary attack failed: {e}")
            return CrackingResult(
                success=False,
                attack_mode="dictionary",
                time_taken=(datetime.now() - start_time).total_seconds(),
                error=str(e)
            )
        finally:
            self.cleanup_temp_files()
    
    async def run_bruteforce_attack(
        self,
        hash_value: str,
        charset: str,
        min_length: int,
        max_length: int,
        hash_mode: int = 0,
        timeout: int = 1800
    ) -> CrackingResult:
        """执行优化的暴力破解攻击"""
        start_time = datetime.now()
        
        try:
            # 验证参数
            if min_length < 1 or max_length > 20:
                raise ValidationError("Invalid password length range")
            
            if min_length > max_length:
                raise ValidationError("min_length cannot be greater than max_length")
            
            # 创建哈希文件
            hash_file = self._create_temp_file(hash_value, ".hash")
            
            # 构建命令
            cmd = [
                self.hashcat_path,
                "-m", str(hash_mode),
                "-a", "3",  # 暴力破解
                hash_file,
                "--increment",
                "--increment-min", str(min_length),
                "--increment-max", str(max_length),
                "--quiet",
                "--potfile-disable",
                "--outfile-format", "2",
                "--status",
                "--status-timer", "30",
                charset
            ]
            
            logger.info(f"Running bruteforce attack: {charset} ({min_length}-{max_length} chars)")
            
            # 执行命令
            result = await self._execute_hashcat(cmd, timeout)
            
            return CrackingResult(
                success=result["success"],
                plaintext=result.get("plaintext"),
                attack_mode="bruteforce",
                time_taken=(datetime.now() - start_time).total_seconds(),
                error=result.get("error"),
                hashcat_exit_code=result.get("exit_code")
            )
            
        except Exception as e:
            logger.error(f"Bruteforce attack failed: {e}")
            return CrackingResult(
                success=False,
                attack_mode="bruteforce",
                time_taken=(datetime.now() - start_time).total_seconds(),
                error=str(e)
            )
        finally:
            self.cleanup_temp_files()
    
    async def run_mask_attack(
        self,
        hash_value: str,
        mask: str,
        hash_mode: int = 0,
        timeout: int = 600
    ) -> CrackingResult:
        """执行掩码攻击"""
        start_time = datetime.now()
        
        try:
            # 验证掩码格式
            if not self._validate_mask(mask):
                raise ValidationError(f"Invalid mask format: {mask}")
            
            # 创建哈希文件
            hash_file = self._create_temp_file(hash_value, ".hash")
            
            # 构建命令
            cmd = [
                self.hashcat_path,
                "-m", str(hash_mode),
                "-a", "3",  # 掩码攻击
                hash_file,
                "--quiet",
                "--potfile-disable",
                "--outfile-format", "2",
                "--status",
                "--status-timer", "15",
                mask
            ]
            
            logger.info(f"Running mask attack: {mask}")
            
            # 执行命令
            result = await self._execute_hashcat(cmd, timeout)
            
            return CrackingResult(
                success=result["success"],
                plaintext=result.get("plaintext"),
                attack_mode="mask",
                time_taken=(datetime.now() - start_time).total_seconds(),
                error=result.get("error"),
                hashcat_exit_code=result.get("exit_code")
            )
            
        except Exception as e:
            logger.error(f"Mask attack failed: {e}")
            return CrackingResult(
                success=False,
                attack_mode="mask",
                time_taken=(datetime.now() - start_time).total_seconds(),
                error=str(e)
            )
        finally:
            self.cleanup_temp_files()
    
    def _validate_mask(self, mask: str) -> bool:
        """验证掩码格式"""
        valid_chars = set("?luds")
        i = 0
        while i < len(mask):
            if mask[i] == '?':
                if i + 1 >= len(mask) or mask[i + 1] not in valid_chars:
                    return False
                i += 2
            else:
                i += 1
        return True
    
    async def _execute_hashcat(self, cmd: List[str], timeout: int) -> Dict[str, Any]:
        """执行hashcat命令的统一方法"""
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=timeout
                )
            except asyncio.TimeoutError:
                process.kill()
                return {
                    "success": False,
                    "error": f"Timeout after {timeout} seconds",
                    "exit_code": -1
                }
            
            exit_code = process.returncode
            stdout_text = stdout.decode('utf-8', errors='ignore')
            stderr_text = stderr.decode('utf-8', errors='ignore')
            
            # 解析结果
            if exit_code == 0:
                # 查找破解结果
                plaintext = self._parse_cracked_output(stdout_text)
                return {
                    "success": True,
                    "plaintext": plaintext,
                    "exit_code": exit_code
                }
            else:
                # 分析失败原因
                error_msg = self._analyze_error(exit_code, stderr_text)
                return {
                    "success": False,
                    "error": error_msg,
                    "exit_code": exit_code
                }
                
        except Exception as e:
            raise HashcatError(f"Failed to execute hashcat: {e}")
    
    def _parse_cracked_output(self, output: str) -> Optional[str]:
        """解析破解输出"""
        for line in output.strip().split('\n'):
            if ':' in line:
                parts = line.split(':', 1)
                if len(parts) == 2:
                    return parts[1]
        return None
    
    def _analyze_error(self, exit_code: int, stderr: str) -> str:
        """分析错误信息"""
        error_messages = {
            1: "Exhausted - 搜索空间已用尽，未找到匹配项",
            2: "Invalid argument or parameter",
            -1: "Unknown error",
            -2: "Aborted by user"
        }
        
        base_msg = error_messages.get(exit_code, f"Hashcat exited with code {exit_code}")
        
        if stderr:
            # 提取关键错误信息
            if "No hashes loaded" in stderr:
                return "No valid hashes found in input"
            elif "Kernel build error" in stderr:
                return "GPU/OpenCL error - try CPU mode"
            elif "cudaMemcpy" in stderr:
                return "GPU memory error - reduce workload"
            else:
                return f"{base_msg}: {stderr[:200]}"
        
        return base_msg
    
    async def get_hashcat_keyspace(self, charset: str, min_length: int, max_length: int) -> int:
        """计算密钥空间"""
        try:
            cmd = [
                self.hashcat_path,
                "--keyspace",
                "-a", "3",
                "--increment",
                "--increment-min", str(min_length),
                "--increment-max", str(max_length),
                charset
            ]
            
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await process.communicate()
            
            if process.returncode == 0:
                return int(stdout.decode('utf-8').strip())
            else:
                logger.error(f"Failed to get keyspace: {stderr.decode('utf-8')}")
                return 0
                
        except Exception as e:
            logger.error(f"Error calculating keyspace: {e}")
            return 0
    
    async def get_hashcat_info(self) -> Dict[str, Any]:
        """获取hashcat信息"""
        try:
            # 获取版本信息
            version_process = await asyncio.create_subprocess_exec(
                self.hashcat_path, "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            version_stdout, _ = await version_process.communicate()
            version = version_stdout.decode('utf-8').strip()
            
            # 获取设备信息
            devices_process = await asyncio.create_subprocess_exec(
                self.hashcat_path, "-I",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            devices_stdout, _ = await devices_process.communicate()
            devices = devices_stdout.decode('utf-8')
            
            return {
                "version": version,
                "devices": devices,
                "supported_hash_modes": self.hash_modes
            }
            
        except Exception as e:
            logger.error(f"Error getting hashcat info: {e}")
            return {"error": str(e)}
    
    def _split_keyspace(self, total_keyspace: int, num_parts: int) -> List[Tuple[int, int]]:
        """
        分割密钥空间为多个部分
        
        Args:
            total_keyspace: 总密钥空间大小
            num_parts: 分割数量
            
        Returns:
            List[Tuple[start_index, end_index]]: 分割后的密钥空间范围列表
        """
        if total_keyspace <= 0 or num_parts <= 0:
            return [(0, 0)]
        
        part_size = total_keyspace // num_parts
        remainder = total_keyspace % num_parts
        
        parts = []
        start = 0
        
        for i in range(num_parts):
            end = start + part_size - 1
            if i < remainder:
                end += 1
            parts.append((start, end))
            start = end + 1
        
        return parts
    
    async def run_distributed_bruteforce(
        self,
        hash_value: str,
        charset: str,
        min_length: int,
        max_length: int,
        hash_mode: int = 0,
        num_nodes: int = 4,
        node_id: int = 0,
        timeout: int = 1800
    ) -> CrackingResult:
        """
        执行分布式暴力破解攻击
        
        Args:
            hash_value: 目标哈希值
            charset: 字符集
            min_length: 最小密码长度
            max_length: 最大密码长度
            hash_mode: hashcat哈希模式
            num_nodes: 总节点数量
            node_id: 当前节点ID (0-based)
            timeout: 超时时间
            
        Returns:
            CrackingResult: 破解结果
        """
        start_time = datetime.now()
        
        try:
            # 计算总密钥空间
            total_keyspace = await self.get_hashcat_keyspace(charset, min_length, max_length)
            if total_keyspace <= 0:
                raise ValidationError("Invalid keyspace size")
            
            # 分割密钥空间
            key_ranges = self._split_keyspace(total_keyspace, num_nodes)
            if node_id >= len(key_ranges):
                raise ValidationError(f"Node ID {node_id} exceeds available ranges")
            
            start_index, end_index = key_ranges[node_id]
            
            # 创建哈希文件
            hash_file = self._create_temp_file(hash_value, ".hash")
            
            # 构建分布式命令
            cmd = [
                self.hashcat_path,
                "-m", str(hash_mode),
                "-a", "3",  # 暴力破解
                hash_file,
                "--increment",
                "--increment-min", str(min_length),
                "--increment-max", str(max_length),
                "--skip", str(start_index),
                "--limit", str(end_index - start_index + 1),
                "--quiet",
                "--potfile-disable",
                "--outfile-format", "2",
                "--status",
                "--status-timer", "30",
                charset
            ]
            
            logger.info(f"Running distributed bruteforce (node {node_id}/{num_nodes-1}): "
                       f"keyspace {start_index}-{end_index} of {total_keyspace}")
            
            # 执行命令
            result = await self._execute_hashcat(cmd, timeout)
            
            return CrackingResult(
                success=result["success"],
                plaintext=result.get("plaintext"),
                attack_mode=f"distributed_bruteforce_node_{node_id}",
                time_taken=(datetime.now() - start_time).total_seconds(),
                error=result.get("error"),
                hashcat_exit_code=result.get("exit_code")
            )
            
        except Exception as e:
            logger.error(f"Distributed bruteforce attack failed: {e}")
            return CrackingResult(
                success=False,
                attack_mode=f"distributed_bruteforce_node_{node_id}",
                time_taken=(datetime.now() - start_time).total_seconds(),
                error=str(e)
            )
        finally:
            self.cleanup_temp_files()
    
    async def run_distributed_dictionary(
        self,
        hash_value: str,
        wordlist_path: str,
        hash_mode: int = 0,
        num_nodes: int = 4,
        node_id: int = 0,
        rules_file: Optional[str] = None,
        timeout: int = 300
    ) -> CrackingResult:
        """
        执行分布式字典攻击
        
        Args:
            hash_value: 目标哈希值
            wordlist_path: 字典文件路径
            hash_mode: hashcat哈希模式
            num_nodes: 总节点数量
            node_id: 当前节点ID (0-based)
            rules_file: 规则文件路径
            timeout: 超时时间
            
        Returns:
            CrackingResult: 破解结果
        """
        start_time = datetime.now()
        
        try:
            # 验证输入
            if not os.path.exists(wordlist_path):
                raise ValidationError(f"Wordlist file not found: {wordlist_path}")
            
            # 获取字典总行数
            line_count = await self._get_file_line_count(wordlist_path)
            if line_count <= 0:
                raise ValidationError("Empty wordlist")
            
            # 分割字典行范围
            line_ranges = self._split_keyspace(line_count, num_nodes)
            if node_id >= len(line_ranges):
                raise ValidationError(f"Node ID {node_id} exceeds available ranges")
            
            start_line, end_line = line_ranges[node_id]
            
            # 创建哈希文件
            hash_file = self._create_temp_file(hash_value, ".hash")
            
            # 构建分布式字典命令
            cmd = [
                self.hashcat_path,
                "-m", str(hash_mode),
                "-a", "0",  # 字典攻击
                hash_file,
                wordlist_path,
                "--skip", str(start_line),
                "--limit", str(end_line - start_line + 1),
                "--quiet",
                "--potfile-disable",
                "--outfile-format", "2",
                "--status",
                "--status-timer", "10"
            ]
            
            if rules_file and os.path.exists(rules_file):
                cmd.extend(["-r", rules_file])
            
            logger.info(f"Running distributed dictionary (node {node_id}/{num_nodes-1}): "
                       f"lines {start_line}-{end_line} of {line_count}")
            
            # 执行命令
            result = await self._execute_hashcat(cmd, timeout)
            
            return CrackingResult(
                success=result["success"],
                plaintext=result.get("plaintext"),
                attack_mode=f"distributed_dictionary_node_{node_id}",
                time_taken=(datetime.now() - start_time).total_seconds(),
                error=result.get("error"),
                hashcat_exit_code=result.get("exit_code")
            )
            
        except Exception as e:
            logger.error(f"Distributed dictionary attack failed: {e}")
            return CrackingResult(
                success=False,
                attack_mode=f"distributed_dictionary_node_{node_id}",
                time_taken=(datetime.now() - start_time).total_seconds(),
                error=str(e)
            )
        finally:
            self.cleanup_temp_files()
    
    async def _get_file_line_count(self, file_path: str) -> int:
        """获取文件行数"""
        try:
            process = await asyncio.create_subprocess_exec(
                "wc", "-l", file_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()
            
            if process.returncode == 0:
                output = stdout.decode('utf-8').strip()
                return int(output.split()[0])
            else:
                logger.error(f"Failed to get line count: {stderr.decode('utf-8')}")
                return 0
        except Exception as e:
            logger.error(f"Error getting line count: {e}")
            return 0


def create_hashcat_tools(hashcat_path: str = "hashcat") -> List[ToolFunction]:
    """创建优化的hashcat工具函数集"""
    
    hashcat_tools = HashcatTools(hashcat_path)
    
    tools = [
        ToolFunction(
            name="analyze_hash",
            description="智能分析哈希值，识别类型、特征并提供破解建议",
            parameters={
                "type": "object",
                "properties": {
                    "hash_value": {
                        "type": "string",
                        "description": "要分析的哈希值"
                    }
                },
                "required": ["hash_value"]
            },
            function=hashcat_tools.analyze_hash
        ),
        
        ToolFunction(
            name="run_dictionary_attack",
            description="执行字典攻击破解哈希值",
            parameters={
                "type": "object",
                "properties": {
                    "hash_value": {"type": "string", "description": "目标哈希值"},
                    "wordlist_path": {"type": "string", "description": "字典文件路径"},
                    "hash_mode": {"type": "integer", "description": "hashcat哈希模式", "default": 0},
                    "rules_file": {"type": "string", "description": "规则文件路径(可选)"},
                    "timeout": {"type": "integer", "description": "超时时间(秒)", "default": 300}
                },
                "required": ["hash_value", "wordlist_path"]
            },
            function=hashcat_tools.run_dictionary_attack
        ),
        
        ToolFunction(
            name="run_bruteforce_attack",
            description="执行暴力破解攻击",
            parameters={
                "type": "object",
                "properties": {
                    "hash_value": {"type": "string", "description": "目标哈希值"},
                    "charset": {"type": "string", "description": "字符集(?l=小写, ?u=大写, ?d=数字, ?s=特殊字符)"},
                    "min_length": {"type": "integer", "description": "最小密码长度"},
                    "max_length": {"type": "integer", "description": "最大密码长度"},
                    "hash_mode": {"type": "integer", "description": "hashcat哈希模式", "default": 0},
                    "timeout": {"type": "integer", "description": "超时时间(秒)", "default": 1800}
                },
                "required": ["hash_value", "charset", "min_length", "max_length"]
            },
            function=hashcat_tools.run_bruteforce_attack
        ),
        
        ToolFunction(
            name="run_mask_attack",
            description="执行掩码攻击，用于已知密码格式的情况",
            parameters={
                "type": "object",
                "properties": {
                    "hash_value": {"type": "string", "description": "目标哈希值"},
                    "mask": {"type": "string", "description": "掩码模式，如?d?d?d?d表示4位数字"},
                    "hash_mode": {"type": "integer", "description": "hashcat哈希模式", "default": 0},
                    "timeout": {"type": "integer", "description": "超时时间(秒)", "default": 600}
                },
                "required": ["hash_value", "mask"]
            },
            function=hashcat_tools.run_mask_attack
        ),
        
        ToolFunction(
            name="get_hashcat_keyspace",
            description="计算暴力破解的密钥空间大小",
            parameters={
                "type": "object",
                "properties": {
                    "charset": {"type": "string", "description": "字符集"},
                    "min_length": {"type": "integer", "description": "最小长度"},
                    "max_length": {"type": "integer", "description": "最大长度"}
                },
                "required": ["charset", "min_length", "max_length"]
            },
            function=hashcat_tools.get_hashcat_keyspace
        ),
        
        ToolFunction(
            name="get_hashcat_info",
            description="获取hashcat版本信息、设备信息和支持的哈希模式",
            parameters={
                "type": "object",
                "properties": {},
                "required": []
            },
            function=hashcat_tools.get_hashcat_info
        ),
        
        ToolFunction(
            name="run_distributed_bruteforce",
            description="执行分布式暴力破解攻击，支持多节点并行",
            parameters={
                "type": "object",
                "properties": {
                    "hash_value": {"type": "string", "description": "目标哈希值"},
                    "charset": {"type": "string", "description": "字符集(?l=小写, ?u=大写, ?d=数字, ?s=特殊字符)"},
                    "min_length": {"type": "integer", "description": "最小密码长度"},
                    "max_length": {"type": "integer", "description": "最大密码长度"},
                    "hash_mode": {"type": "integer", "description": "hashcat哈希模式", "default": 0},
                    "num_nodes": {"type": "integer", "description": "总节点数量", "default": 4},
                    "node_id": {"type": "integer", "description": "当前节点ID (0-based)", "default": 0},
                    "timeout": {"type": "integer", "description": "超时时间(秒)", "default": 1800}
                },
                "required": ["hash_value", "charset", "min_length", "max_length"]
            },
            function=hashcat_tools.run_distributed_bruteforce
        ),
        
        ToolFunction(
            name="run_distributed_dictionary",
            description="执行分布式字典攻击，支持多节点并行处理字典文件",
            parameters={
                "type": "object",
                "properties": {
                    "hash_value": {"type": "string", "description": "目标哈希值"},
                    "wordlist_path": {"type": "string", "description": "字典文件路径"},
                    "hash_mode": {"type": "integer", "description": "hashcat哈希模式", "default": 0},
                    "num_nodes": {"type": "integer", "description": "总节点数量", "default": 4},
                    "node_id": {"type": "integer", "description": "当前节点ID (0-based)", "default": 0},
                    "rules_file": {"type": "string", "description": "规则文件路径(可选)"},
                    "timeout": {"type": "integer", "description": "超时时间(秒)", "default": 300}
                },
                "required": ["hash_value", "wordlist_path"]
            },
            function=hashcat_tools.run_distributed_dictionary
        )
    ]
    
    return tools