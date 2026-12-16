 PHASE 1:-----------------

1. What is a MicroVM?
A MicroVM (Micro Virtual Machine) is a lightweight virtual machine designed to provide the isolation and security of a traditional virtual machine while minimizing startup time and resource consumption.

Think of it as a very small computer running inside another computer.

It has:
- Its own kernel.
- Its own memory.
- Its own virtual CPU.
- Its own isolated execution environment.
- Its own filesystem.
Traditional VM vs MicroVM
Traditional VM

Usually designed to run complete operating systems with broader hardware virtualization features.

MicroVM

A minimal VM optimized for fast provisioning, isolation and reduced overhead.
Example
Suppose 100 users send code to your backend service for execution.

You don't want all users' code running inside your main application process.

Instead:
1. Your backend receives a request.
2. It creates or allocates an isolated MicroVM.
3. The user's code runs inside that MicroVM.
4. The result is returned to the user.
5. The MicroVM is cleaned up or reused according to your lifecycle design.
Why do we need MicroVMs?

Because they provide stronger isolation than ordinary application-level process isolation while being lightweight enough for workloads that need rapid startup.
2. Why Firecracker instead of Docker?
This is one of the most important interview questions.

First, understand that Docker and Firecracker solve related but different problems.

Docker

Containerization technology.

Docker containers share the host operating system's kernel.
Firecracker

Lightweight virtual machine monitor (VMM).

Firecracker uses hardware virtualization to run guest operating systems with separate guest kernels.
Architectural difference
Feature	Docker	Firecracker
Technology	Container	MicroVM
Kernel	Shared host kernel	Separate guest kernel
Isolation	Process/kernel isolation	Hardware virtualization
Startup	Usually very fast	Designed for fast VM startup
Overhead	Generally lower	Higher than containers
Security boundary	Container isolation	VM isolation


Why choose Firecracker?
Imagine you're building a service where multiple users submit untrusted code.

With Docker, containers share the host kernel. A kernel vulnerability can potentially affect the host and other workloads.

Firecracker provides a stronger isolation boundary through hardware virtualization.

It is particularly useful for:
- Serverless computing.
- Untrusted code execution.
- Multi-tenant infrastructure.
- Isolated workloads.
Important: Docker isn't inherently insecure. It has extensive security features, but its isolation model is different.
Interview answer
"I chose Firecracker because my objective is to provide isolated execution environments. Docker shares the host kernel, whereas Firecracker uses hardware virtualization and gives each MicroVM its own guest kernel. This makes Firecracker a better fit when stronger isolation between potentially untrusted workloads is important."
3. Why is 500ms difficult?
500 milliseconds means half a second.

Your challenge is to start a MicroVM within approximately half a second.

That sounds easy until you understand everything involved in VM startup.
What happens during VM startup?
A simplified lifecycle:
1. Allocate resources.
2. Configure virtual CPUs and memory.
3. Configure networking and storage.
4. Load the guest kernel.
5. Start the virtual machine.
6. Boot the guest operating system.
7. Wait until the guest is ready.
Each operation consumes time.
Why is it difficult?
Because traditional VM startup involves several initialization operations.

For example:
Operation	Why it takes time
Resource allocation	Memory and CPU setup
Kernel loading	Guest kernel initialization
Device configuration	Virtual hardware setup
Guest boot	Operating system initialization
Application startup	Workload initialization


The total time is approximately:
\[
T_{total}=T_{setup}+T_{boot}+T_{ready}
\]
Your target is:
\[
T_{total}\leq 500ms
\]
Achieving this consistently is difficult because startup time depends on hardware, kernel configuration, workload size and resource contention.
How can you approach this challenge?
Three important techniques:

1. VM Pooling

Keep pre-created MicroVMs available so that requests don't always need to wait for a complete VM boot.

2. Minimal Guest OS

Use a lightweight guest kernel and minimal initialization.

3. Snapshot/Restore

Restore a previously saved VM state rather than booting a VM from scratch.

Important distinction: Your challenge should define whether 500ms measures VM creation, VM boot, or application readiness. These are different benchmarks.
4. What is a Cold Start?
A cold start occurs when a new execution environment must be initialized before it can handle a request.

Imagine your service receives a request.

There are two situations:

Cold Start

(New environment)
1. Request arrives.
2. New MicroVM must be initialized.
3. Guest OS boots.
4. Application initializes.
5. Request gets executed.
Warm Start

(Ready environment available)
1. Request arrives.
2. An already-running, ready MicroVM is allocated.
3. Request gets executed.
Real-world example
Suppose your service receives two requests:
- Request A: No MicroVM is available, so the service needs to start one.
- Request B: A ready MicroVM is already available in the pool.
Request B can generally be handled much faster.
Why does cold start matter?
Because it directly affects:
- Response latency.
- User experience.
- Infrastructure performance.
- Ability to meet the 500ms target.
Interview answer:

"Cold start is the time required to initialize a new execution environment before it can process a workload. I can reduce cold-start latency using pre-warmed MicroVMs, snapshots and minimal guest configurations."
5. What is Idempotency?
This is extremely important when building backend infrastructure.

Idempotency means that performing the same operation multiple times produces the same intended result as performing it once.
Real-world example
Suppose your backend receives this request:
POST /microvms

The backend starts a MicroVM.

However, the network times out before the client receives the response.

The client doesn't know whether the VM was created successfully.

So it retries the request.

Without idempotency:

(Problem)
1. First request creates VM-101.
2. Response gets lost.
3. Client retries.
4. Second request creates VM-102.
Result: Two MicroVMs created for one logical operation.

With idempotency:

(Correct behavior)
1. Client sends request with an idempotency key.
2. Backend creates VM-101 and stores the key.
3. Response gets lost.
4. Client retries using the same key.
5. Backend recognizes the key and returns the existing operation/result.
Result: No duplicate MicroVM creation.
Example request
POST /microvms
Idempotency-Key: request-12345

Your backend maintains a record of:
Idempotency key	VM ID	Status
request-12345	VM-101	RUNNING


When the same key arrives again, the backend checks its existing record.
Important implementation details
A robust idempotency implementation should handle:
- Duplicate requests.
- Concurrent requests using the same key.
- Failed VM creation.
- Requests with the same key but different payloads.
- Expiration and cleanup of idempotency records.
Interview answer:

"Idempotency ensures that retries don't create duplicate resources. I use an idempotency key to identify a logical operation and persist its state so that repeated requests return the existing operation rather than creating another MicroVM."
6. What is a VM Pool?
A VM Pool is a collection of pre-created MicroVMs maintained by a service so that incoming requests can obtain an available VM without waiting for a complete boot process.

Think of it like a parking lot.

Instead of building a new parking space every time a car arrives, you maintain available spaces.
Architecture
Suppose your VM pool contains five MicroVMs.
VM	Status
VM-101	Available
VM-102	Available
VM-103	Allocated
VM-104	Available
VM-105	Available


A new request arrives.

Your backend:
1. Receives the request.
2. Checks the VM pool.
3. Finds an available MicroVM.
4. Allocates it to the request.
5. Marks it as unavailable to other requests.
6. Replenishes the pool when necessary.
What happens when the pool is empty?
Suppose all five MicroVMs are allocated.

Now another request arrives.

Your service needs to decide whether to:
- Create a new MicroVM.
- Wait for an existing VM to become available.
- Return an error if capacity is exhausted.
This is called resource management.
Important VM Pool concepts
Concept	Meaning
Minimum pool size	Minimum number of ready VMs
Maximum pool size	Maximum number of VMs
Allocation	Assigning a VM to a request
Replenishment	Creating replacement VMs
Cleanup	Removing unused or unhealthy VMs
Health check	Checking whether a VM is usable


One critical point: Never give the same VM to two requests simultaneously unless your execution model explicitly supports that isolation and concurrency.

Also, a reused VM must be reset or replaced appropriately to prevent one user's data or execution state from leaking into another user's environment.


WSL status => 
PS C:\WINDOWS\system32> wsl --status
Default Distribution: Ubuntu-22.04
Default Version: 2

Architecture:

Windows 11
    │
    ▼
WSL2 Ubuntu
    │
    ▼
Linux Kernel Features
    │
    ▼
KVM
    │
    ▼
Firecracker
    │
    ▼
MicroVM


------------------------------------------------------------------PHASE 2:------------------------------------------------------------------------

Question 1: Kernel vs. Root FilesystemThe kernel and the root filesystem (rootfs) play distinct roles in a virtual machine (VM) or microVM:AspectKernelRoot Filesystem (rootfs)RoleCore OS program managing CPU, memory, devices, and system calls.Directory tree (/bin, /etc, /lib, /var, app code) mounted as /.ExecutionRuns in privileged kernel space to mediate hardware and processes.Supplies user-space binaries, libraries, config files, and runtime environment.AnalogyThe engine and steering system of a car.The cabin, dashboard, cargo, and passenger items inside the car.

Question 2: If the Kernel Is MissingCan a VM boot?
No.Why? Without a kernel image, the virtual machine monitor (such as Firecracker) has no operating system code to load into guest memory or start executing on virtual CPUs. There is no scheduler, memory manager, or driver layer to initialize hardware or launch the first user-space process (PID 1).

Question 3: If the Root Filesystem Is MissingCan a VM boot? 
Not to a working OS or application (unless an initramfs is supplied that handles everything in memory).What would happen? The kernel itself can start initializing and mount virtual filesystems (proc, sys, dev), but once it tries to mount the root block device and execute init (such as /sbin/init or /init), it fails. The guest triggers a kernel panic with a message like VFS: Unable to mount root fs or No working init found.

Question 4: Where Your Future Microservice Fits
Client
  ↓
Control Plane / Orchestrator / API Gateway (or routing layer)
  ↓
Firecracker
  ↓
MicroVM (Kernel + RootFS + Your Microservice)
Depending on whether ? represents management/routing or network traffic, it fits in one of two places:Inside the MicroVM (inside the rootfs): Your actual microservice code runs inside the MicroVM (packaged in the rootfs alongside its runtime/dependencies) so it gets hardware-level isolation.Above Firecracker (?):Control plane / scheduler / orchestrator: Creates, configures, starts, and stops Firecracker microVMs via Firecracker's API (often through a wrapper or jailer).API gateway / reverse proxy / load balancer: Routes incoming Client requests to the right MicroVM's network interface or IP address. (In Firecracker, guest network traffic passes through a host TAP device and virtualized VirtIO network device rather than through the Firecracker management API itself.)

Firecracker Components

1. firecracker
   - Creates MicroVMs
   - Manages virtual hardware

2. jailer
   - Security sandbox

3. Kernel
   - Guest OS kernel

4. RootFS
   - Guest filesystem

Hypervisor Responsibilities:-

Virtual CPU
Virtual RAM
Device Emulation
Boot Process

Guest OS Responsibilities:-

Process Management
Memory Management
Filesystem Access
Networking

Why 500ms is achievable:

- Kernel is preloaded
- RootFS already exists
- Snapshots avoid full boot
- VM pools avoid cold starts
- No asset download during request processing
----------------------------------------------PHASE 3---------------------------------------------------------------------------------------------

