import { useState, useEffect } from 'react'
import ChessPlayerCard from './components/Card.jsx'
import ChessStatsCard from './components/Basic_stats.jsx'
import PrevStatsCard from './components/Prev_stats.jsx'
import ChessAccuracyStats from './components/Accuracy.jsx' 
import ChessMoveTypeStats from './components/MoveType.jsx'
import BookStatsAndBlunderPosition from './components/BookMove.jsx'
import RecentGamesComponent from './components/RecentGame.jsx'
import ChessOpeningStats from './components/Opening.jsx'
function App() {
  const [data, setData] = useState({})
  const [ratingdata, setRatingData] = useState({})
  const [gamedata, setGameData] = useState({})

  useEffect(() => {
    fetch('http://localhost:5000/user?name=jughead_iv')
      .then(response => response.json())
      .then(json => {
        setData(json);
      })
      .catch(error => console.error('Error fetching data:', error));

    }, []);
  useEffect(()=>{
    fetch('http://localhost:5000/ratings?name=jughead_iv')
      .then(response => response.json())
      .then(json => {
        setRatingData(json);
      })
      .catch(error => console.error('Error fetching rating data:', error));
    },[]);
    
  useEffect(()=>{
    fetch('http://localhost:5000/games?name=jughead_iv')
      .then(response => response.json())
      .then(json => {
        console.log(json);
        setGameData(json);
      })
      .catch(error => console.error('Error fetching rating data:', error));
    },[]);

  return (
    <> 
      <div className='w-full'>
        <div className="bg-black flex w-full">
          
          {/* LEFT COLUMN */}
          <div className="flex flex-col w-100">
            {data.CardData && <ChessPlayerCard playerData={data.CardData} />}
            {ratingdata.record && ratingdata.last && ratingdata.best && (
              <ChessStatsCard ratingData={ratingdata} />
            )}
            {data.move_type && <ChessMoveTypeStats statsData={data.move_type} />}
          </div>

          {/* RIGHT COLUMN */}
          <div className='w-full'>
            {data.accuracy_data && <ChessAccuracyStats statsData={data.accuracy_data} />}
            {data.opening_data && <ChessOpeningStats statsData={data.opening_data} />}
            {data.prev_stat && <PrevStatsCard statsData={data.prev_stat} />}
          </div>
        </div>
        <div className="bg-black flex w-full">

        <RecentGamesComponent/>
        {/* Render only after data arrives */}
        {data.book_move && (
          <BookStatsAndBlunderPosition statsData={data.book_move} />
        )}
        </div>
      </div>
    </>
  )
}

export default App
