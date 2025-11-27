export default function ChessPlayerCard({ playerData }) {


  const formatDate = (timestamp) => {
    return new Date(timestamp * 1000).toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric'
    });
  };

  const getTimeAgo = (timestamp) => {
    const seconds = Math.floor(Date.now() / 1000 - timestamp);
    const intervals = {
      year: 31536000,
      month: 2592000,
      week: 604800,
      day: 86400,
      hour: 3600,
      minute: 60
    };

    for (const [unit, secondsInUnit] of Object.entries(intervals)) {
      const interval = Math.floor(seconds / secondsInUnit);
      if (interval >= 1) {
        return `${interval} ${unit}${interval !== 1 ? 's' : ''} ago`;
      }
    }
    return 'Just now';
  };

  return (
    <div className="bg-[#121110] border border-[#252525]">
      {/* Header */}
      <div className="p-4 border-b border-[#252525]">
        <div className="flex items-center gap-3">
          <img
            src={playerData.avatar}
            alt={playerData.name}
            className="w-12 h-12 rounded border border-[#252525]"
          />
          <div className="flex-1 min-w-0">
            <h3 className="text-sm font-semibold text-white truncate">{playerData.name}</h3>
            <p className="text-xs text-[#8e8e8e] truncate">@{playerData.username}</p>
          </div>
        </div>
      </div>

      {/* Stats Grid */}
      <div className="p-4 border-b border-[#252525]">
        <div className="grid grid-cols-3 gap-3 text-center">
          <div>
            <p className="text-[0.65rem] text-[#8e8e8e] mb-1 uppercase tracking-wider font-medium">League</p>
            <p className="text-xs font-semibold text-white">{playerData.league}</p>
          </div>
          <div>
            <p className="text-[0.65rem] text-[#8e8e8e] mb-1 uppercase tracking-wider font-medium">Followers</p>
            <p className="text-xs font-semibold text-white">{playerData.followers}</p>
          </div>
          <div>
            <p className="text-[0.65rem] text-[#8e8e8e] mb-1 uppercase tracking-wider font-medium">Country</p>
            <p className="text-xs font-semibold text-white">{playerData.country.slice(-2)}</p>
          </div>
        </div>
      </div>

      {/* Details */}
      <div className="p-4 space-y-2 text-xs">
        <div className="flex justify-between">
          <span className="text-[#8e8e8e] uppercase tracking-wide text-[0.65rem] font-medium">Joined</span>
          <span className="text-[#9ca3af] font-medium">{formatDate(playerData.joined)}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-[#8e8e8e] uppercase tracking-wide text-[0.65rem] font-medium">Last Active</span>
          <span className="text-[#9ca3af] font-medium">{getTimeAgo(playerData.last_online)}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-[#8e8e8e] uppercase tracking-wide text-[0.65rem] font-medium">Status</span>
          <span className="text-[#9ca3af] capitalize font-medium">{playerData.status}</span>
        </div>
      </div>
    </div>
  );
}