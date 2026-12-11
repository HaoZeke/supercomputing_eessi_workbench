`myquota` reports the filesystem containing your home. On BeeGFS its capacity figure is the shared space.

```bash
myquota
df -h "$HOME" "/scratch/$USER"
du -sh "$HOME"
```
