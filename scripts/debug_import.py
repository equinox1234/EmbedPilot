import sys

print("Python executable:", sys.executable)
print("Python prefix:", sys.prefix)
print("Python base prefix:", sys.base_prefix)
import importlib

# 断点 1：检查模块是否已经加载
before = "embedpilot" in sys.modules

# 断点 2：查找模块
spec = importlib.util.find_spec("embedpilot")

# 断点 3：加载模块
module = importlib.import_module("embedpilot")

# 断点 4：检查模块缓存
after = "embedpilot" in sys.modules

# 断点 5：再次导入
module2 = importlib.import_module("embedpilot")

# 断点 6：验证是否为同一个对象
same = module is module2

print("Before:", before)
print("After:", after)
print("Module:", module)
print("Origin:", spec.origin)
print("Same object:", same)
print("Module ID:", id(module))

print("Module2 ID:", id(module2))