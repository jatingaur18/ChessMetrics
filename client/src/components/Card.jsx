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
    <div className="bg-black border border-slate-800">
      {/* Header */}
      <div className="p-4 border-b border-slate-800">
        <div className="flex items-center gap-3">
          <img 
            src={playerData.avatar} 
            alt={playerData.name}
            className="w-12 h-12 rounded border border-slate-700"
          />
          <div className="flex-1 min-w-0">
            <h3 className="text-sm font-medium text-slate-100 truncate">{playerData.name}</h3>
            <p className="text-xs text-slate-500 truncate">@{playerData.username}</p>
          </div>
        </div>
      </div>

      {/* Stats Grid */}
      <div className="p-4 border-b border-slate-800">
        <div className="grid grid-cols-3 gap-3 text-center">
          <div>
            <p className="text-xs text-slate-500 mb-1">League</p>
            <p className="text-xs font-medium text-slate-200">{playerData.league}</p>
          </div>
          <div>
            <p className="text-xs text-slate-500 mb-1">Followers</p>
            <p className="text-xs font-medium text-slate-200">{playerData.followers}</p>
          </div>
          <div>
            <p className="text-xs text-slate-500 mb-1">Country</p>
            <p className="text-xs font-medium text-slate-200">{playerData.country.slice(-2)}</p>
          </div>
        </div>
      </div>

      {/* Details */}
      <div className="p-4 space-y-2 text-xs">
        <div className="flex justify-between">
          <span className="text-slate-500">Joined</span>
          <span className="text-slate-300">{formatDate(playerData.joined)}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-slate-500">Last Active</span>
          <span className="text-slate-300">{getTimeAgo(playerData.last_online)}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-slate-500">Status</span>
          <span className="text-slate-300 capitalize">{playerData.status}</span>
        </div>
      </div>
    </div>
  );
}