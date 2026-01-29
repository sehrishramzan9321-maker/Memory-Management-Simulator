import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
import math
import random
import time

# DATA STRUCTURES
class Block:
    def __init__(self, start, size, free=True, owner=None):
        self.start = start
        self.size = size
        self.free = free
        self.owner = owner

    def end(self):
        return self.start + self.size - 1

class Process:
    def __init__(self, name, size):
        self.name = name
        self.size = size
        self.segments = {}  # For segmentation mode
        self.color = f"#{random.randint(50, 200):02x}{random.randint(50, 200):02x}{random.randint(50, 200):02x}"

# MEMORY MANAGERS
class ContiguousManager:
    def __init__(self, total):
        self.total = total
        self.blocks = [Block(0, total, True, None)]

    def allocate(self, proc, size, algo):
        candidates = [(i, b) for i, b in enumerate(self.blocks)
                      if b.free and b.size >= size]
        if not candidates:
            return False, "No suitable free block found"

        if algo == "First":
            idx = candidates[0][0]
        elif algo == "Best":
            idx = min(candidates, key=lambda x: x[1].size)[0]
        else:  # Worst
            idx = max(candidates, key=lambda x: x[1].size)[0]

        block = self.blocks[idx]
        allocated = Block(block.start, size, False, proc)
        self.blocks[idx] = allocated
        
        if block.size > size:
            remaining = Block(block.start + size,
                              block.size - size,
                              True, None)
            self.blocks.insert(idx + 1, remaining)
        return True, f"Allocated {size} units at address {allocated.start}"

    def deallocate(self, proc):
        changed = False
        for b in self.blocks:
            if b.owner == proc:
                b.free = True
                b.owner = None
                changed = True
        if changed:
            self.merge()

    def merge(self):
        merged = []
        for b in self.blocks:
            if merged and merged[-1].free and b.free:
                merged[-1].size += b.size
            else:
                merged.append(b)
        self.blocks = merged

    def used_memory(self):
        return sum(b.size for b in self.blocks if not b.free)

    def free_memory(self):
        return sum(b.size for b in self.blocks if b.free)

    def fragmentation(self):
        free_blocks = [b.size for b in self.blocks if b.free]
        if not free_blocks:
            return 0
        return 100 - (max(free_blocks) / sum(free_blocks)) * 100 if sum(free_blocks) > 0 else 0

class PagingManager:
    def __init__(self, total, frame_size):
        self.frame_size = frame_size
        self.frames = [None] * (total // frame_size)
        self.page_tables = {}

    def allocate(self, proc, size):
        pages = math.ceil(size / self.frame_size)
        free = [i for i, f in enumerate(self.frames) if f is None]
        if len(free) < pages:
            return False, f"Need {pages} pages, only {len(free)} free"

        table = {}
        for p in range(pages):
            frame = free[p]
            self.frames[frame] = (proc, p)
            table[p] = frame
        self.page_tables[proc] = table
        return True, f"Allocated {pages} pages"

    def deallocate(self, proc):
        for i, f in enumerate(self.frames):
            if f and f[0] == proc:
                self.frames[i] = None
        if proc in self.page_tables:
            del self.page_tables[proc]

    def used_memory(self):
        return sum(1 for f in self.frames if f is not None) * self.frame_size

    def free_memory(self):
        return sum(1 for f in self.frames if f is None) * self.frame_size

class SegmentationManager:
    def __init__(self, total):
        self.total = total
        self.blocks = [Block(0, total, True, None)]
        self.segment_tables = {}  # {proc_name: {segment_name: (base, limit)}}

    def allocate(self, proc, segments):
        # segments is a dict: {segment_name: size}
        allocated_blocks = []
        temp_blocks = self.blocks.copy()  # Work on copy for rollback
        
        for seg_name, size in segments.items():
            placed = False
            for i, b in enumerate(temp_blocks):
                if b.free and b.size >= size:
                    # Allocate this segment
                    allocated = Block(b.start, size, False, f"{proc}:{seg_name}")
                    temp_blocks[i] = allocated
                    
                    if b.size > size:
                        remaining = Block(b.start + size, b.size - size, True, None)
                        temp_blocks.insert(i + 1, remaining)
                    
                    allocated_blocks.append((seg_name, b.start, size))
                    placed = True
                    break
            
            if not placed:
                return False, f"Could not allocate segment '{seg_name}' of size {size}"
        
        # Success - update actual blocks
        self.blocks = temp_blocks
        
        # Create segment table for this process
        seg_table = {}
        for seg_name, base, limit in allocated_blocks:
            seg_table[seg_name] = (base, limit)
        
        self.segment_tables[proc] = seg_table
        return True, f"Allocated {len(segments)} segments"

    def deallocate(self, proc):
        # Remove all segments of this process
        for b in self.blocks:
            if b.owner and b.owner.startswith(proc + ":"):
                b.free = True
                b.owner = None
        
        self.merge()
        
        if proc in self.segment_tables:
            del self.segment_tables[proc]

    def merge(self):
        merged = []
        for b in self.blocks:
            if merged and merged[-1].free and b.free:
                merged[-1].size += b.size
            else:
                merged.append(b)
        self.blocks = merged

    def used_memory(self):
        return sum(b.size for b in self.blocks if not b.free)

    def free_memory(self):
        return sum(b.size for b in self.blocks if b.free)

# MAIN APPLICATION
class MemorySimulatorApp:
    def __init__(self, root):
        self.root = root
        root.title("Memory Management Simulator")
        root.geometry("1400x900")
        
        # Navy blue color scheme
        self.colors = {
            "navy_dark": "#0A1F5C",
            "navy_medium": "#1A3F8C",
            "navy_light": "#2A5FBC",
            "bg_light": "#F0F4FF",
            "text_light": "#E6F0FF",
            "accent_gold": "#FFD700",
            "free_memory": "#4A6572",
            "used_memory": "#5DADE2"
        }
        
        root.configure(bg=self.colors["navy_dark"])
        
        self.total_memory = 1024  # 1MB default
        self.frame_size = 64
        self.mode = tk.StringVar(value="Contiguous")
        self.algorithm = tk.StringVar(value="First")
        self.process_colors = {}
        self.processes = {}  # Store Process objects
        self.last_redraw_time = 0
        self.redraw_scheduled = False
        
        self.init_managers()
        self.build_ui()
        self.safe_redraw()

    def init_managers(self):
        self.contig = ContiguousManager(self.total_memory)
        self.paging = PagingManager(self.total_memory, self.frame_size)
        self.segment = SegmentationManager(self.total_memory)

    def build_ui(self):
        # Header
        header = tk.Frame(self.root, bg=self.colors["navy_dark"], height=70)
        header.pack(fill="x", padx=10, pady=(10, 0))
        
        tk.Label(header, 
                text="Memory Management Simulator",
                font=("Segoe UI", 20, "bold"),
                bg=self.colors["navy_dark"],
                fg=self.colors["accent_gold"]).pack(pady=10)
        
        tk.Label(header,
                text="Operating System Project",
                font=("Segoe UI", 12),
                bg=self.colors["navy_dark"],
                fg=self.colors["text_light"]).pack()

        # Control Panel
        controls = tk.Frame(self.root, bg=self.colors["navy_medium"])
        controls.pack(fill="x", padx=10, pady=10)

        # Memory Configuration
        tk.Label(controls, text="Total Memory (KB):", 
                bg=self.colors["navy_medium"], fg="white").pack(side="left", padx=5)
        self.mem_entry = tk.Entry(controls, width=10)
        self.mem_entry.insert(0, str(self.total_memory))
        self.mem_entry.pack(side="left", padx=5)
        
        tk.Button(controls, text="Apply", bg=self.colors["navy_light"],
                 fg="white", command=self.apply_memory).pack(side="left", padx=10)

        # Mode Selection - Added Segmentation
        for text in ["Contiguous", "Paging", "Segmentation"]:
            rb = tk.Radiobutton(controls, text=text, variable=self.mode,
                               value=text, bg=self.colors["navy_medium"],
                               fg="white", command=self.mode_changed)
            rb.pack(side="left", padx=10)

        # Algorithm Selection
        tk.Label(controls, text="Algorithm:", 
                bg=self.colors["navy_medium"], fg="white").pack(side="left", padx=5)
        algo_combo = ttk.Combobox(controls, values=["First", "Best", "Worst"],
                                 textvariable=self.algorithm, width=8)
        algo_combo.pack(side="left", padx=5)

        # Action Buttons
        tk.Button(controls, text="Add Process", bg=self.colors["navy_light"],
                 fg="white", command=self.add_process).pack(side="left", padx=10)
        tk.Button(controls, text="Remove Process", bg=self.colors["navy_light"],
                 fg="white", command=self.remove_process).pack(side="left", padx=5)
        tk.Button(controls, text="Reset", bg="#DC3545",
                 fg="white", command=self.reset_all).pack(side="left", padx=10)

        # Main Content Area
        content = tk.Frame(self.root, bg=self.colors["navy_dark"])
        content.pack(fill="both", expand=True, padx=10, pady=5)

        # Memory Visualization
        vis_frame = tk.Frame(content, bg=self.colors["navy_dark"])
        vis_frame.pack(fill="both", expand=True)
        
        tk.Label(vis_frame, text="Memory Visualization",
                font=("Segoe UI", 12, "bold"),
                bg=self.colors["navy_dark"],
                fg=self.colors["accent_gold"]).pack(anchor="w", pady=(0, 5))
        
        self.canvas = tk.Canvas(vis_frame, height=250, bg=self.colors["bg_light"],
                               highlightthickness=1, highlightbackground=self.colors["navy_light"])
        self.canvas.pack(fill="x", padx=5, pady=5)

        # Legend
        legend = tk.Frame(vis_frame, bg=self.colors["navy_dark"])
        legend.pack(fill="x", pady=5)
        
        tk.Label(legend, text="■ Free", fg=self.colors["free_memory"],
                bg=self.colors["navy_dark"]).pack(side="left", padx=20)
        tk.Label(legend, text="■ Used", fg=self.colors["used_memory"],
                bg=self.colors["navy_dark"]).pack(side="left", padx=20)

        # Information Panel
        info_frame = tk.Frame(content, bg=self.colors["navy_dark"])
        info_frame.pack(fill="both", expand=True, pady=10)

        # Statistics
        stats_frame = tk.LabelFrame(info_frame, text="Statistics",
                                   bg=self.colors["navy_dark"], fg="white",
                                   font=("Segoe UI", 11, "bold"))
        stats_frame.pack(side="left", fill="both", expand=True, padx=(0, 5))
        
        self.stats_text = tk.Text(stats_frame, height=15, width=40,
                                 bg=self.colors["navy_light"], fg="white",
                                 font=("Consolas", 10))
        self.stats_text.pack(fill="both", expand=True, padx=10, pady=10)

        # Tables Frame (for Paging and Segmentation tables)
        tables_frame = tk.LabelFrame(info_frame, text="Memory Tables",
                                    bg=self.colors["navy_dark"], fg="white",
                                    font=("Segoe UI", 11, "bold"))
        tables_frame.pack(side="right", fill="both", expand=True, padx=(5, 0))
        
        # Create notebook for different tables
        self.tables_notebook = ttk.Notebook(tables_frame)
        self.tables_notebook.pack(fill="both", expand=True, padx=5, pady=5)
        
        # Paging Table Tab
        self.paging_table_frame = tk.Frame(self.tables_notebook, bg=self.colors["navy_light"])
        self.tables_notebook.add(self.paging_table_frame, text="Page Tables")
        
        # Treeview for paging table
        self.paging_tree = ttk.Treeview(self.paging_table_frame, columns=("Process", "Page", "Frame"), 
                                        show="headings", height=8)
        self.paging_tree.heading("Process", text="Process")
        self.paging_tree.heading("Page", text="Page #")
        self.paging_tree.heading("Frame", text="Frame #")
        self.paging_tree.column("Process", width=80)
        self.paging_tree.column("Page", width=60)
        self.paging_tree.column("Frame", width=60)
        
        paging_scrollbar = ttk.Scrollbar(self.paging_table_frame, orient="vertical", 
                                        command=self.paging_tree.yview)
        self.paging_tree.configure(yscrollcommand=paging_scrollbar.set)
        self.paging_tree.pack(side="left", fill="both", expand=True)
        paging_scrollbar.pack(side="right", fill="y")
        
        # Segmentation Table Tab
        self.seg_table_frame = tk.Frame(self.tables_notebook, bg=self.colors["navy_light"])
        self.tables_notebook.add(self.seg_table_frame, text="Segment Tables")
        
        # Treeview for segmentation table
        self.seg_tree = ttk.Treeview(self.seg_table_frame, columns=("Process", "Segment", "Base", "Limit"), 
                                     show="headings", height=8)
        self.seg_tree.heading("Process", text="Process")
        self.seg_tree.heading("Segment", text="Segment")
        self.seg_tree.heading("Base", text="Base")
        self.seg_tree.heading("Limit", text="Limit")
        self.seg_tree.column("Process", width=80)
        self.seg_tree.column("Segment", width=80)
        self.seg_tree.column("Base", width=60)
        self.seg_tree.column("Limit", width=60)
        
        seg_scrollbar = ttk.Scrollbar(self.seg_table_frame, orient="vertical", 
                                     command=self.seg_tree.yview)
        self.seg_tree.configure(yscrollcommand=seg_scrollbar.set)
        self.seg_tree.pack(side="left", fill="both", expand=True)
        seg_scrollbar.pack(side="right", fill="y")

        # Log Panel
        log_frame = tk.LabelFrame(content, text="Operation Log",
                                 bg=self.colors["navy_dark"], fg="white",
                                 font=("Segoe UI", 11, "bold"))
        log_frame.pack(fill="x", pady=(10, 0))
        
        self.log_text = tk.Text(log_frame, height=8,
                               bg=self.colors["navy_light"], fg="white",
                               font=("Consolas", 10))
        self.log_text.pack(fill="both", expand=True, padx=10, pady=10)

        # Status Bar
        self.status_bar = tk.Label(self.root, text="Ready",
                                  bg=self.colors["navy_medium"], fg="white",
                                  anchor="w")
        self.status_bar.pack(fill="x", side="bottom")

    # ACTION HANDLERS
    def apply_memory(self):
        try:
            self.total_memory = int(self.mem_entry.get())
            if self.total_memory <= 0:
                raise ValueError
        except:
            messagebox.showerror("Error", "Invalid memory size")
            return
        self.reset_all()

    def add_process(self):
        proc_name = simpledialog.askstring("Process", "Process name:")
        if not proc_name:
            return
            
        if proc_name in self.processes:
            self.log(f"Process '{proc_name}' already exists", "warning")
            return
            
        # Generate random color for process
        if proc_name not in self.process_colors:
            self.process_colors[proc_name] = f"#{random.randint(50, 200):02x}{random.randint(50, 200):02x}{random.randint(50, 200):02x}"

        if self.mode.get() == "Paging":
            size = simpledialog.askinteger("Size", "Process size (KB):")
            if not size:
                return
            success, msg = self.paging.allocate(proc_name, size)
            if success:
                # Create process object
                proc = Process(proc_name, size)
                self.processes[proc_name] = proc
                
        elif self.mode.get() == "Segmentation":
            # Ask for segments
            seg_count = simpledialog.askinteger("Segments", "Number of segments (1-5):", minvalue=1, maxvalue=5)
            if not seg_count:
                return
            
            segments = {}
            for i in range(seg_count):
                seg_name = simpledialog.askstring(f"Segment {i+1}", f"Segment {i+1} name (e.g., Code, Data, Stack):")
                if not seg_name:
                    return
                seg_size = simpledialog.askinteger(f"Segment {i+1}", f"{seg_name} size (KB):", minvalue=1)
                if not seg_size:
                    return
                segments[seg_name] = seg_size
            
            success, msg = self.segment.allocate(proc_name, segments)
            if success:
                # Create process object with segments
                total_size = sum(segments.values())
                proc = Process(proc_name, total_size)
                proc.segments = segments
                self.processes[proc_name] = proc
                
        else:  # Contiguous
            size = simpledialog.askinteger("Size", "Process size (KB):")
            if not size:
                return
            success, msg = self.contig.allocate(proc_name, size, self.algorithm.get())
            if success:
                # Create process object
                proc = Process(proc_name, size)
                self.processes[proc_name] = proc

        timestamp = time.strftime("%H:%M:%S")
        if success:
            self.log(f"ADD {proc_name} -> SUCCESS: {msg}", "success")
            self.status_bar.config(text=f"Process '{proc_name}' added successfully")
        else:
            self.log(f"ADD {proc_name} -> FAILED: {msg}", "error")
            self.status_bar.config(text=f"Failed to add process '{proc_name}'")
        
        self.safe_redraw()

    def remove_process(self):
        proc_name = simpledialog.askstring("Remove", "Process name:")
        if not proc_name:
            return
            
        if self.mode.get() == "Paging":
            self.paging.deallocate(proc_name)
        elif self.mode.get() == "Segmentation":
            self.segment.deallocate(proc_name)
        else:
            self.contig.deallocate(proc_name)
            
        # Remove from processes dict
        if proc_name in self.processes:
            del self.processes[proc_name]
            
        timestamp = time.strftime("%H:%M:%S")
        self.log(f"REMOVE {proc_name}", "info")
        self.status_bar.config(text=f"Process '{proc_name}' removed")
        
        if proc_name in self.process_colors:
            del self.process_colors[proc_name]
            
        self.safe_redraw()

    def reset_all(self):
        self.init_managers()
        self.process_colors = {}
        self.processes = {}
        self.log_text.delete("1.0", "end")
        self.status_bar.config(text="Memory reset")
        self.safe_redraw()

    def mode_changed(self):
        self.safe_redraw()

    def log(self, message, msg_type="info"):
        timestamp = time.strftime("%H:%M:%S")
        
        if msg_type == "error":
            prefix = "❌"
            color = "#FF6B6B"
        elif msg_type == "warning":
            prefix = "⚠️"
            color = "#FFA726"
        elif msg_type == "success":
            prefix = "✅"
            color = "#66BB6A"
        else:
            prefix = "ℹ️"
            color = "#42A5F5"
        
        self.log_text.insert("end", f"{prefix} [{timestamp}] {message}\n")
        self.log_text.see("end")
        self.log_text.update_idletasks()  # Force update

    # VISUALIZATION - FIXED PERFORMANCE
    
    def safe_redraw(self):
        """Safe redraw that prevents freezing"""
        if not self.redraw_scheduled:
            self.redraw_scheduled = True
            self.root.after(100, self._perform_redraw)  # Schedule redraw after 100ms

    def _perform_redraw(self):
        """Actual redraw function"""
        try:
            self.redraw_scheduled = False
            self.update_display()
        except Exception as e:
            print(f"Redraw error: {e}")

    def update_display(self):
        """Update all display components"""
        self.draw_memory()
        self.update_statistics()
        self.update_tables()

    def draw_memory(self):
        """Draw memory visualization with performance optimization"""
        self.canvas.delete("all")
        canvas_width = self.canvas.winfo_width() - 40
        
        if canvas_width < 100:
            return

        x = 20
        y = 50
        
        if self.mode.get() == "Paging":
            frames = self.paging.frames
            frame_count = len(frames)
            frame_width = min(80, (canvas_width - 40) / max(frame_count, 1))
            
            for i in range(min(frame_count, 100)):  # Limit to 100 frames for performance
                frame_x = x + i * frame_width
                frame = frames[i]
                
                if frame is None:  # Free frame
                    color = self.colors["free_memory"]
                    label = f"F{i}\nFREE"
                else:
                    proc = frame[0]
                    color = self.process_colors.get(proc, self.colors["used_memory"])
                    label = f"F{i}\n{proc}\nP{frame[1]}"
                
                self.canvas.create_rectangle(frame_x, y, frame_x + frame_width - 2, y + 100,
                                            fill=color, outline=self.colors["navy_dark"])
                self.canvas.create_text(frame_x + frame_width/2, y + 50,
                                       text=label, font=("Segoe UI", 8))
            
            if frame_count > 100:
                self.canvas.create_text(canvas_width/2, y + 120,
                                       text=f"... and {frame_count - 100} more frames",
                                       font=("Segoe UI", 9))
            
            # Draw frames label
            self.canvas.create_text(canvas_width/2, 30,
                                   text=f"Page Frames (Size: {self.frame_size}KB)",
                                   font=("Segoe UI", 11, "bold"),
                                   fill=self.colors["navy_dark"])
                                   
            used = self.paging.used_memory()
            free = self.paging.free_memory()
            frag = 0  # No fragmentation in paging
            
        elif self.mode.get() == "Segmentation":
            blocks = self.segment.blocks
            total_size = sum(b.size for b in blocks)
            
            for block in blocks:
                width = (block.size / total_size) * (canvas_width - 40)
                
                if block.free:
                    color = self.colors["free_memory"]
                    if width > 30:  # Only label if wide enough
                        label = f"FREE\n{block.size}KB"
                    else:
                        label = ""
                else:
                    # Extract process name from owner (format: "proc:segment")
                    if ":" in block.owner:
                        proc_name = block.owner.split(":")[0]
                    else:
                        proc_name = block.owner
                    
                    color = self.process_colors.get(proc_name, self.colors["used_memory"])
                    if width > 40:
                        seg_name = block.owner.split(":")[1] if ":" in block.owner else "Seg"
                        label = f"{proc_name[:3]}\n{seg_name[:3]}\n{block.size}KB"
                    else:
                        label = ""
                
                self.canvas.create_rectangle(x, y, x + width - 2, y + 100,
                                            fill=color, outline=self.colors["navy_dark"])
                if label:
                    self.canvas.create_text(x + width/2, y + 50,
                                           text=label, font=("Segoe UI", 7),
                                           fill="white" if block.free else "black")
                x += width
            
            # Draw memory label
            self.canvas.create_text(canvas_width/2, 30,
                                   text="Segmented Memory",
                                   font=("Segoe UI", 11, "bold"),
                                   fill=self.colors["navy_dark"])
            
            used = self.segment.used_memory()
            free = self.segment.free_memory()
            frag = 0  # Segmentation has fragmentation but we're not calculating it
            
        else:  # Contiguous
            blocks = self.contig.blocks
            total_size = sum(b.size for b in blocks)
            
            for block in blocks:
                width = (block.size / total_size) * (canvas_width - 40)
                
                if block.free:
                    color = self.colors["free_memory"]
                    label = f"FREE\n{block.size}KB" if width > 40 else ""
                else:
                    proc = block.owner
                    color = self.process_colors.get(proc, self.colors["used_memory"])
                    if width > 60:
                        label = f"{proc}\n{block.size}KB"
                    else:
                        label = f"{proc[:3]}\n{block.size}KB" if width > 40 else ""
                
                self.canvas.create_rectangle(x, y, x + width - 2, y + 100,
                                            fill=color, outline=self.colors["navy_dark"])
                if label:
                    self.canvas.create_text(x + width/2, y + 50,
                                           text=label, font=("Segoe UI", 8),
                                           fill="white" if block.free else "black")
                x += width
            
            # Draw memory label
            self.canvas.create_text(canvas_width/2, 30,
                                   text="Contiguous Memory",
                                   font=("Segoe UI", 11, "bold"),
                                   fill=self.colors["navy_dark"])
            
            used = self.contig.used_memory()
            free = self.contig.free_memory()
            frag = self.contig.fragmentation()
        
        self.canvas.update_idletasks()  # Force update

    def update_statistics(self):
        """Update statistics display"""
        if self.mode.get() == "Paging":
            used = self.paging.used_memory()
            free = self.paging.free_memory()
            frag = 0
            mode_info = f"Frame Size: {self.frame_size} KB\nTotal Frames: {len(self.paging.frames)}\nUsed Frames: {used // self.frame_size}\nFree Frames: {free // self.frame_size}"
            
        elif self.mode.get() == "Segmentation":
            used = self.segment.used_memory()
            free = self.segment.free_memory()
            frag = 0
            mode_info = f"Total Segments: {len([b for b in self.segment.blocks if not b.free])}\nProcesses: {len(self.segment.segment_tables)}"
            
        else:  # Contiguous
            used = self.contig.used_memory()
            free = self.contig.free_memory()
            frag = self.contig.fragmentation()
            mode_info = f"Total Blocks: {len(self.contig.blocks)}\nFree Blocks: {len([b for b in self.contig.blocks if b.free])}\nUsed Blocks: {len([b for b in self.contig.blocks if not b.free])}"

        stats = f"""
MEMORY STATISTICS
{'-' * 30}
Mode: {self.mode.get()}
Algorithm: {self.algorithm.get()}

Total Memory: {self.total_memory:,} KB
Used Memory:  {used:,} KB ({used/self.total_memory*100:.1f}%)
Free Memory:  {free:,} KB ({free/self.total_memory*100:.1f}%)
Fragmentation: {frag:.2f} %

{self.mode.get().upper()} INFO
{'-' * 30}
{mode_info}
"""

        self.stats_text.delete("1.0", "end")
        self.stats_text.insert("1.0", stats)
        
        # Update status bar
        self.status_bar.config(text=f"Mode: {self.mode.get()} | "
                                  f"Used: {used:,} KB | Free: {free:,} KB | "
                                  f"Fragmentation: {frag:.1f}%")

    def update_tables(self):
        """Update the paging and segmentation tables"""
        # Clear both tables
        for item in self.paging_tree.get_children():
            self.paging_tree.delete(item)
        
        for item in self.seg_tree.get_children():
            self.seg_tree.delete(item)
        
        # Update paging table
        for proc, table in self.paging.page_tables.items():
            for page, frame in table.items():
                self.paging_tree.insert("", "end", values=(proc, page, frame))
        
        # Update segmentation table
        for proc, seg_table in self.segment.segment_tables.items():
            for seg_name, (base, limit) in seg_table.items():
                self.seg_tree.insert("", "end", values=(proc, seg_name, base, limit))
        
        # Show/hide appropriate notebook tabs based on mode
        if self.mode.get() == "Paging":
            self.tables_notebook.tab(0, state="normal")  # Show paging tab
            self.tables_notebook.tab(1, state="disabled")  # Hide segmentation tab
            self.tables_notebook.select(0)  # Select paging tab
        elif self.mode.get() == "Segmentation":
            self.tables_notebook.tab(0, state="disabled")  # Hide paging tab
            self.tables_notebook.tab(1, state="normal")  # Show segmentation tab
            self.tables_notebook.select(1)  # Select segmentation tab
        else:  # Contiguous
            # Both tabs disabled for contiguous mode
            self.tables_notebook.tab(0, state="disabled")
            self.tables_notebook.tab(1, state="disabled")

# RUN APPLICATION
if __name__ == "__main__":
    root = tk.Tk()
    app = MemorySimulatorApp(root)
    
    # Run main loop
    root.mainloop()