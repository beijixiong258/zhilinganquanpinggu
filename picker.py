"""Keep tkinter on the main thread; return only the path, never the file data."""
import tkinter as tk
from tkinter.filedialog import askopenfilename

if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = askopenfilename(parent=root, title="选择 cys2 权重或分卷",
                           filetypes=[("cys2", "*.safetensors *.safetensors.part*"), ("所有文件", "*")])
    root.destroy()
    print(path)
