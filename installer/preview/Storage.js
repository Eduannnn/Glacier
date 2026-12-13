.pragma library

// The preview uses decimal megabytes, matching the capacities on the drives.
function capacity(mb) {
    if (mb >= 1000000) return Number((mb / 1000000).toFixed(2)) + " TB"
    if (mb >= 1000) return Number((mb / 1000).toFixed(2)) + " GB"
    if (mb < 1) return Math.ceil(mb * 1000) + " KB"
    return Number(mb.toFixed(1)) + " MB"
}

function freeSpace(mb) {
    return {name: "Unallocated", format: "", mb: mb, color: "#768391", number: 0}
}

function partition(name, format, mb, number, color) {
    return {name: name, format: format, mb: mb, number: number, color: color}
}

function path(drive, part) {
    if (!part.number) return "—"
    return "/dev/" + drive.path + (/\d$/.test(drive.path) ? "p" : "") + part.number
}

function devices() {
    return [
        {model: "Samsung 980 Pro", path: "nvme0n1", system: "Windows 11", connection: "NVMe SSD",
         mb: 1000000, parts: [
            partition("Startup files", "FAT32", 300, 1, "#bca0fa"),
            partition("Windows 11", "NTFS", 998500, 2, "#77d4f3"),
            partition("Recovery tools", "NTFS", 1200, 3, "#71d9ae")
         ]},
        {model: "Crucial MX500", path: "sda", system: "Empty disk", connection: "SATA SSD",
         mb: 500000, parts: [freeSpace(500000)]},
        {model: "SanDisk Ultra", path: "sdb", system: "Glacier USB", connection: "USB",
         mb: 32000, protectedMedia: true, parts: [
            partition("Glacier Installer", "ISO 9660", 5700, 1, "#77d4f3"), freeSpace(26300)
         ]}
    ]
}

// Replace a free extent or an existing partition without renumbering its neighbours.
function change(parts, index, action, name, format, mb) {
    const result = parts.slice()
    const current = parts[index]
    if (action === "Delete") {
        const start = index > 0 && !parts[index - 1].number ? index - 1 : index
        const end = index + 1 < parts.length && !parts[index + 1].number ? index + 1 : index
        const size = parts.slice(start, end + 1).reduce((total, part) => total + part.mb, 0)
        result.splice(start, end - start + 1, freeSpace(size))
    } else if (action === "Format") {
        result[index] = partition(name, format, current.mb, current.number, current.color)
    } else {
        let number = 1
        while (parts.some(part => part.number === number)) number++
        const colors = ["#77d4f3", "#bca0fa", "#71d9ae", "#ffc688", "#f0a5c3"]
        result[index] = partition(name, format, mb, number, colors[(number - 1) % colors.length])
        if (mb < current.mb) result.splice(index + 1, 0, freeSpace(current.mb - mb))
    }
    return result
}
