# DMA for EPEL

This is a packaging repo that builds EPEL-compatible RPM packages for the [dma MTA](https://github.com/corecode/dma). If you are trying to install dma on your enterprise linux server, the resulting RPMs are conveniently available in yum repos on COPR: <https://copr.fedorainfracloud.org/coprs/nwinterer/dma/>

RPMs are provided for both amd64 and aarch64 and all EL releases since EL8 (inclusive). Additional architectures and older EL releases can easily be added upon request, so feel free to create an issue if your system isn't supported.

## Installation Instructions

1. enable the [EPEL repository](https://docs.fedoraproject.org/en-US/epel/getting-started/), if you haven't already
1. add repo: `sudo dnf copr enable nwinterer/dma`
1. install *dma*[^1] package: `sudo dnf install dma`
    - **dma:** stable release (with support for AUTH PLAIN backported from upstream)
    - **dma-git:** development release
1. edit configuration files, if needed (see *dma(8)* man page for details)
    - *primary configuration*: `/etc/dma/dma.conf`
    - *relay credentials*: `/etc/dma/auth.conf`
1. select dma as your mta provider in /etc/alternatives: `sudo alternatives --config mta`
1. enable queue timer to support deferred delivery: `sudo systemctl enable --now dma-queue.timer`
1. send some email using the *sendmail* interface or an MUA (such as *mutt* or *s-nail*)

[^1]: SELinux label mappings are included in sperate `dma-selinux` and `dma-git-selinux` packages, which are conditionally installed as dependencies if the `selinux-policy-targeted` package is installed. `debuginfo` and `debugsource` packages are also optionally available for each target.
